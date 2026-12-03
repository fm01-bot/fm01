import base64
import io
import ipaddress
import re
from typing import Any, Literal
from urllib.parse import quote, quote_plus

import discord
from args import Bot as BotArg
from args import (
	Category,
	Emoji,
	ForumChannel,
	Guild,
	IPAddress,
	Member,
	PartialEmoji,
	Role,
	StageChannel,
	Template,
	TextChannel,
	User,
	VoiceChannel,
)
from core import Bot, Context, group
from discord import app_commands
from discord.ext import commands
from emoji.unicode_codes import EMOJI_DATA
from helpers.regex import DISCORD_TEMPLATE

_MC_ADDRESS_RE = re.compile(r"^[A-Za-z0-9._-]+(?::\d{1,5})?$")
_EMOJI_NAME_RE = re.compile(r"[^A-Za-z0-9_]")

WMO_WEATHER_KEYS: dict[int, str] = {
	0: "clear",
	1: "mainly_clear",
	2: "partly_cloudy",
	3: "overcast",
	45: "fog",
	48: "fog",
	51: "drizzle",
	53: "drizzle",
	55: "drizzle",
	56: "freezing_drizzle",
	57: "freezing_drizzle",
	61: "rain",
	63: "rain",
	65: "heavy_rain",
	66: "freezing_rain",
	67: "freezing_rain",
	71: "snow",
	73: "snow",
	75: "heavy_snow",
	77: "snow",
	80: "rain_showers",
	81: "rain_showers",
	82: "heavy_rain",
	85: "snow_showers",
	86: "snow_showers",
	95: "thunderstorm",
	96: "thunderstorm",
	99: "thunderstorm",
}


class StealEmojiView(discord.ui.View):
	"""Interactive button that adds a viewed custom emoji to the current server."""

	def __init__(
		self,
		bot: Bot,
		emoji: discord.Emoji | discord.PartialEmoji,
		author_id: int,
		button_label: str,
	) -> None:
		super().__init__(timeout=120.0)
		self.bot = bot
		self.emoji = emoji
		self.author_id = author_id
		self.steal_button = discord.ui.Button(label=button_label, style=discord.ButtonStyle.primary)
		self.steal_button.callback = self._steal
		self.add_item(self.steal_button)

	async def interaction_check(self, interaction: discord.Interaction) -> bool:
		return interaction.user.id == self.author_id

	async def _send_ephemeral(self, interaction: discord.Interaction, msg: Any, *, followup: bool = False) -> None:
		content: str | None = None
		embeds: list[discord.Embed] = []
		if isinstance(msg, dict):
			raw_content = msg.get("content")
			content = str(raw_content) if raw_content is not None else None
			raw_embeds = msg.get("embeds")
			if isinstance(raw_embeds, list):
				embeds = raw_embeds
			elif isinstance(msg.get("embed"), discord.Embed):
				embeds = [msg["embed"]]
		else:
			content = str(msg)
		if followup:
			await interaction.followup.send(content=content or "", embeds=embeds, ephemeral=True)
		else:
			await interaction.response.send_message(content=content, embeds=embeds, ephemeral=True)

	async def _steal(self, interaction: discord.Interaction) -> None:
		guild = interaction.guild
		if guild is None or not isinstance(interaction.user, discord.Member):
			return
		perms = interaction.user.guild_permissions
		if not (perms.manage_expressions or perms.create_expressions):
			msg = await self.bot.custom_response.get_message(
				"info.emoji.steal.no_permission", interaction, convert_embeds=True
			)
			await self._send_ephemeral(interaction, msg)
			return
		await interaction.response.defer(ephemeral=True)
		try:
			image_bytes = await self.emoji.read()
			safe_name = _EMOJI_NAME_RE.sub("_", self.emoji.name or "emoji")[:32]
			if len(safe_name) < 2:
				safe_name = f"emoji_{self.emoji.id or 0}"[:32]
			reason_raw = await self.bot.custom_response.get_message(
				"info.emoji.steal.reason", guild, user=interaction.user
			)
			created = await guild.create_custom_emoji(
				name=safe_name,
				image=image_bytes,
				reason=reason_raw if isinstance(reason_raw, str) else None,
			)
		except (discord.HTTPException, ValueError):
			msg = await self.bot.custom_response.get_message(
				"info.emoji.steal.failed", interaction, convert_embeds=True
			)
			await self._send_ephemeral(interaction, msg, followup=True)
			return
		self.steal_button.disabled = True
		if interaction.message is not None:
			try:
				await interaction.message.edit(view=self)
			except discord.HTTPException:
				pass
		msg = await self.bot.custom_response.get_message(
			"info.emoji.steal.success", interaction, convert_embeds=True, emoji=created
		)
		await self._send_ephemeral(interaction, msg, followup=True)


class Info(commands.Cog, name="Information"):
	def __init__(self, client: Bot):
		self.client = client

	@group()
	async def info(
		self,
		ctx: Context,
		argument: discord.User | discord.abc.GuildChannel | discord.Role | discord.Emoji | discord.PartialEmoji,
	):
		if isinstance(argument, discord.User):
			await self._invoke(ctx, "user", argument)
		elif isinstance(argument, (discord.abc.GuildChannel, discord.Role)):
			# Outside a guild the converters search every guild the bot is in.
			if argument.guild != ctx.guild:
				raise commands.BadArgument
			await self._invoke(ctx, "channel" if isinstance(argument, discord.abc.GuildChannel) else "role", argument)
		elif isinstance(argument, (discord.Emoji, discord.PartialEmoji)):
			await self._invoke(ctx, "emoji", argument)
		else:
			raise commands.BadArgument

	async def _invoke(self, ctx: Context, name: str, argument: Any) -> None:
		"""Run an ``info`` subcommand with its checks, which ``ctx.invoke`` skips."""
		if cmd := self.info.get_command(name):
			await cmd.can_run(ctx)
			await ctx.invoke(cmd, argument)

	@info.command(l10n_key="userinfo", full_aliases=["ui", "userinfo", "user", "memberinfo", "member", "infomember"])
	async def user(self, ctx: Context, user: discord.Member | discord.User | None = None):
		user = user or ctx.author
		if isinstance(user, discord.Member) and user.guild != ctx.guild:
			# Outside a guild the converter finds members of any guild; show only what's public.
			user = self.client.get_user(user.id) or await self.client.fetch_user(user.id)

		if not ctx.guild and type(user) is discord.User:
			await ctx.send("info.user.not_member", member=User.from_user(user))
			return

		if isinstance(user, discord.Member):
			await ctx.send("info.user.member", member=Member.from_member(user))
			return

		if ctx.guild:
			try:
				member = await ctx.guild.fetch_member(user.id)
				await ctx.send("info.user.member", member=Member.from_member(member))
				return
			except discord.NotFound:
				pass
		await ctx.send("info.user.not_member", member=User.from_user(user))

	@info.command(
		user=False,
		l10n_key="serverinfo",
		full_aliases=["serverinfo", "server", "guildinfo", "guild", "si", "infoguild"],
	)
	async def server(self, ctx: Context):
		assert ctx.guild is not None
		await ctx.send("info.server", server=Guild.from_guild(ctx.guild))

	@info.command(user=False, l10n_key="roleinfo")
	async def role(self, ctx: Context, role: discord.Role | None = None):
		role = role or (ctx.author.top_role if isinstance(ctx.author, discord.Member) else None)
		if not role:
			raise commands.BadArgument("role")
		await ctx.send("info.role", role=Role.from_role(role))

	@info.command(user=False, l10n_key="ipinfo", full_aliases=["ipinfo", "ip"])
	async def ip(self, ctx: Context, ip_addr: str):
		try:
			address = ipaddress.ip_address(ip_addr)
		except ValueError:
			raise commands.BadArgument("ip")
		if getattr(address, "scope_id", None) is not None:
			# A scope ID (`fe80::1%eth0`) is free text, so `?` or `#` in it would rewrite the URL; ipinfo can't use it.
			raise commands.BadArgument("ip")
		await ctx.defer()  # slow: calls ipinfo.io
		try:
			ip_json = await self.client.request(f"https://ipinfo.io/{address}/json")
		except RuntimeError:
			raise commands.BadArgument("ip")
		ip = IPAddress(ip_json)
		await ctx.send("info.ip", ip=ip)

	@info.command(l10n_key="botinfo", full_aliases=["botinfo", "bot"])
	async def bot(self, ctx: Context):
		await ctx.send("info.bot", bot=BotArg(self.client))

	def _can_steal_emoji(self, ctx: Context) -> bool:
		if not ctx.guild or not isinstance(ctx.author, discord.Member):
			return False
		perms = ctx.author.guild_permissions
		return bool(perms.manage_expressions or perms.create_expressions)

	@info.command(l10n_key="emojiinfo", full_aliases=["emojiinfo", "einfo", "emoji"])
	async def emoji(self, ctx: Context, emoji_name: str):
		try:
			emoji: discord.Emoji | discord.PartialEmoji = await commands.EmojiConverter().convert(ctx, emoji_name)
		except commands.BadArgument:
			emoji = discord.PartialEmoji.from_str(emoji_name)

		view: discord.ui.View | None = None
		is_custom = isinstance(emoji, discord.Emoji) or (
			isinstance(emoji, discord.PartialEmoji) and emoji.is_custom_emoji()
		)
		already_in_guild = isinstance(emoji, discord.Emoji) and ctx.guild is not None and emoji.guild_id == ctx.guild.id
		if is_custom and not already_in_guild and self._can_steal_emoji(ctx):
			label = await self.client.custom_response.get_message("info.emoji.steal.button", ctx)
			view = StealEmojiView(
				self.client, emoji, ctx.author.id, label if isinstance(label, str) else "Add to server"
			)

		if isinstance(emoji, discord.Emoji):
			if view is not None:
				await ctx.send("info.emoji.custom_emoji", emoji=Emoji.from_emoji(emoji), view=view)
			else:
				await ctx.send("info.emoji.custom_emoji", emoji=Emoji.from_emoji(emoji))
		elif isinstance(emoji, discord.PartialEmoji) and emoji.is_custom_emoji():
			if view is not None:
				await ctx.send("info.emoji.external_emoji", emoji=PartialEmoji.from_emoji(emoji), view=view)
			else:
				await ctx.send("info.emoji.external_emoji", emoji=PartialEmoji.from_emoji(emoji))
		elif isinstance(emoji, discord.PartialEmoji) and emoji.name in EMOJI_DATA:
			await ctx.send("info.emoji.unicode_emoji", emoji=PartialEmoji.from_emoji(emoji))
		else:
			raise commands.BadArgument("emoji")

	@info.command(l10n_key="mcstats", full_aliases=["mcstats", "mc"])
	@app_commands.choices(
		edition=[
			app_commands.Choice(name="mcstats-args-edition-java", value="java"),
			app_commands.Choice(name="mcstats-args-edition-bedrock", value="bedrock"),
		]
	)
	async def minecraft(self, ctx: Context, address: str, edition: Literal["java", "bedrock"] = "java"):
		address = address.strip()
		if not _MC_ADDRESS_RE.fullmatch(address):
			raise commands.BadArgument("address")
		await ctx.defer()
		base = "https://api.mcsrvstat.us/3/" if edition == "java" else "https://api.mcsrvstat.us/bedrock/3/"
		url = base + quote(address, safe=":")
		data: dict[str, Any] = {}
		if self.client.session is not None:
			try:
				async with self.client.session.get(url, headers={"User-Agent": "fm01-bot"}) as resp:
					if resp.status == 200:
						data = await resp.json()
			except Exception:  # noqa: BLE001
				data = {}
		else:
			data = await self.client.request(url)

		if not data or not data.get("online") or data.get("ip") == "127.0.0.1":
			await ctx.send("info.minecraft.offline", address=address)
			return

		motd_lines = data.get("motd", {}).get("clean") or []
		motd = "\n".join(str(line) for line in motd_lines).strip() or "—"
		players = data.get("players") or {}
		file: discord.File | None = None
		icon_raw = data.get("icon")
		if isinstance(icon_raw, str) and "," in icon_raw:
			try:
				png = base64.b64decode(icon_raw.split(",", maxsplit=1)[1])
				file = discord.File(io.BytesIO(png), filename="server_icon.png")
			except (ValueError, TypeError):
				file = None

		kwargs: dict[str, Any] = {
			"address": address,
			"ip": data.get("ip", address),
			"port": data.get("port", 25565 if edition == "java" else 19132),
			"online": players.get("online", 0),
			"max_players": players.get("max", 0),
			"version": data.get("version", "?"),
			"software": data.get("software") or edition.capitalize(),
			"motd": motd[:1000],
		}
		if file is not None:
			await ctx.send("info.minecraft.response", file=file, **kwargs)
		else:
			await ctx.send("info.minecraft.response", **kwargs)

	@info.command(l10n_key="weather", full_aliases=["weather"])
	async def weather(self, ctx: Context, *, location: str):
		query = location.strip()
		if not query or len(query) > 100:
			raise commands.BadArgument("location")
		await ctx.defer()
		geo_url = f"https://geocoding-api.open-meteo.com/v1/search?name={quote_plus(query)}&count=1&format=json"
		try:
			geo = await self.client.request(geo_url)
		except Exception:  # noqa: BLE001
			await ctx.send("info.weather.error")
			return
		results = geo.get("results") if isinstance(geo, dict) else None
		if not results:
			await ctx.send("info.weather.not_found", location=query)
			return
		place = results[0]
		lat, lon = place["latitude"], place["longitude"]
		place_name = place.get("name", query)
		country = place.get("country") or place.get("country_code") or ""
		display_place = f"{place_name}, {country}" if country else place_name

		forecast_url = (
			f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
			"&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,"
			"wind_speed_10m,surface_pressure,cloud_cover"
		)
		try:
			forecast = await self.client.request(forecast_url)
		except Exception:  # noqa: BLE001
			await ctx.send("info.weather.error")
			return
		current = forecast.get("current") if isinstance(forecast, dict) else None
		if not isinstance(current, dict):
			await ctx.send("info.weather.error")
			return

		code = int(current.get("weather_code", -1))
		code_key = WMO_WEATHER_KEYS.get(code, "unknown")
		condition_raw = await self.client.custom_response.get_message(f"info.weather.codes.{code_key}", ctx)
		condition = condition_raw if isinstance(condition_raw, str) else code_key.replace("_", " ").title()

		await ctx.send(
			"info.weather.response",
			location=display_place,
			temperature=round(float(current.get("temperature_2m", 0)), 1),
			feels_like=round(float(current.get("apparent_temperature", 0)), 1),
			humidity=round(float(current.get("relative_humidity_2m", 0))),
			wind_speed=round(float(current.get("wind_speed_10m", 0)), 1),
			pressure=round(float(current.get("surface_pressure", 0))),
			clouds=round(float(current.get("cloud_cover", 0))),
			condition=condition,
		)

	@info.command(user=False, l10n_key="chinfo", full_aliases=["chinfo", "channelinfo", "channel"])
	async def channel(self, ctx: Context, channel: discord.abc.GuildChannel):
		if isinstance(channel, discord.TextChannel):
			await ctx.send("info.channel.text", channel=TextChannel.from_channel(channel))
		elif isinstance(channel, discord.VoiceChannel):
			await ctx.send("info.channel.voice", channel=VoiceChannel.from_channel(channel))
		elif isinstance(channel, discord.CategoryChannel):
			await ctx.send("info.channel.category", category=Category.from_category(channel))
		elif isinstance(channel, discord.ForumChannel):
			await ctx.send("info.channel.forum", channel=ForumChannel.from_channel(channel))
		elif isinstance(channel, discord.StageChannel):
			await ctx.send("info.channel.stage", channel=StageChannel.from_channel(channel))
		else:
			raise commands.BadArgument("channel")

	@info.command(l10n_key="tmplteinfo")
	async def template(self, ctx: Context, template: str):
		await ctx.defer()  # slow: fetches the template from Discord
		regex = DISCORD_TEMPLATE.search(template)
		if regex:
			template_code = regex.group(1)
		elif re.fullmatch(r"[a-zA-Z0-9]{5,}", template):
			template_code = template
		else:
			template_code = None

		if template_code:
			try:
				template_obj = await self.client.fetch_template(template_code)
				return await ctx.send("info.template", template=Template.from_template(template_obj))
			except discord.NotFound:
				pass

		snapshot = await self.client.api.snapshots.get(template.lower())
		if snapshot:
			return await ctx.send("info.template", template=await Template.from_dict(self.client, dict(snapshot)))
		raise commands.BadArgument("template")


async def setup(client: Bot):
	await client.add_cog(Info(client))
