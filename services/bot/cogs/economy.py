import logging
import random
from typing import Literal

import discord
from args import Role, User
from core import Bot, Context, command, group
from core.api import ApiError, InsufficientFunds
from core.cooldowns import shared_cooldown
from discord import app_commands
from discord.ext import commands
from helpers import custom_response, random_helper

from api import ErrorCode
from api import ShopItem as StoredShopItem

logger = logging.getLogger(__name__)


class ShopItem:
	def __init__(self, name: str, price: int, description: str, role: discord.Role | None):
		"""Create a new shop item.

		Args:
			name: The name of the item.
			price: The price of the item.
			description: The description of the item.
			role: The role that is given to the user when they buy the item.

		"""
		self._name = name
		self._price = price
		self._description = description
		self._raw_role: discord.Role | None = role
		self._role: Role | None = Role.from_role(role) if role else None

	@property
	def name(self) -> str:
		"""The name of the item."""
		return self._name

	@property
	def price(self) -> int:
		"""The price of the item."""
		return self._price

	@property
	def description(self) -> str:
		"""The description of the item."""
		return self._description

	@property
	def role(self) -> Role | None:
		"""The role that is given to the user when they buy the item."""
		return self._role

	@property
	def raw_role(self) -> discord.Role | None:
		"""The discord.Role object associated with the item."""
		return self._raw_role

	def __str__(self) -> str:
		return self.name

	def __int__(self) -> int:
		return self.price


@app_commands.guild_only()
@commands.guild_only()
class Economy(commands.GroupCog, name="Economy", group_name="economy"):
	def __init__(self, client: Bot):
		self.client = client
		self.ledger = client.api.economy
		self.custom_response = client.custom_response

	@command(user=False)
	async def leaderboard(self, ctx: commands.Context):
		assert ctx.guild is not None
		entries = await self.ledger.leaderboard(ctx.guild.id, limit=10)
		leaderboard = []
		for number, entry in enumerate(entries, start=1):
			cached_user = self.client.get_user(entry.user_id)
			leaderboard.append(
				{
					"user": User.from_user(cached_user) if cached_user else None,
					"number": number,
					"cash": entry.cash,
					"bank": entry.bank,
				}
			)
		(message,) = await self.custom_response.get_list("leaderboard", ctx, leaderboard)
		await ctx.send(**message)

	@command(user=False)
	@shared_cooldown(3600)
	async def work(self, ctx: Context):
		assert ctx.guild is not None
		amount: int = random.randint(300, 1500)
		await self.ledger.add_money(ctx.guild.id, ctx.author.id, amount)

		await ctx.send("work", amount=amount)

	@command(user=False)
	@shared_cooldown(3600)
	async def crime(self, ctx: Context):
		assert ctx.guild is not None
		amount = random.randint(500, 2000)
		await self.ledger.add_money(ctx.guild.id, ctx.author.id, amount)

		await ctx.send("crime", amount=amount)

	@command(user=False)
	@shared_cooldown(86400)
	async def daily(self, ctx: Context):
		assert ctx.guild is not None
		amount = 5000
		await self.ledger.add_money(ctx.guild.id, ctx.author.id, amount)

		await ctx.send("allowance", amount=amount)

	@command(user=False)
	@app_commands.choices(
		account=[
			app_commands.Choice(name="global-cash", value="cash"),
			app_commands.Choice(name="global-bank", value="bank"),
		]
	)
	@app_commands.checks.has_permissions(administrator=True)
	@commands.has_permissions(administrator=True)
	async def addmoney(
		self,
		ctx: Context,
		member: discord.Member,
		amount: commands.Range[int, 1],
		account: Literal["cash", "bank"] = "cash",
	):
		assert ctx.guild is not None
		await self.ledger.add_money(ctx.guild.id, member.id, amount, account)
		await ctx.send("addmoney.success", amount=amount, member=member)

	@command(user=False)
	@app_commands.choices(
		account=[
			app_commands.Choice(name="global-cash", value="cash"),
			app_commands.Choice(name="global-bank", value="bank"),
		]
	)
	@app_commands.checks.has_permissions(administrator=True)
	@commands.has_permissions(administrator=True)
	async def removemoney(
		self,
		ctx: Context,
		member: discord.Member,
		amount: discord.app_commands.Range[int, 1],
		account: Literal["cash", "bank"] = "cash",
	):
		assert ctx.guild is not None
		try:
			await self.ledger.remove_money(ctx.guild.id, member.id, amount, account)
		except InsufficientFunds:
			await ctx.send("removemoney.errors.balance")
			return
		await ctx.send("removemoney.success", amount=amount, member=member)

	@command(user=False)
	@shared_cooldown(3600)
	async def luck(self, ctx: Context):
		assert ctx.guild is not None
		minimum_balance = 1000
		if (await self.ledger.balance(ctx.guild.id, ctx.author.id)).cash < minimum_balance:
			await ctx.send("luck.errors.balance", amount=minimum_balance)
			return

		amount = random.randint(200, 1000)
		if random_helper.randbool():
			await self.ledger.add_money(ctx.guild.id, ctx.author.id, amount)
			await ctx.send("luck.win", amount=amount)
			return
		try:
			await self.ledger.remove_money(ctx.guild.id, ctx.author.id, amount)
		except InsufficientFunds:
			await ctx.send("luck.errors.balance", amount=minimum_balance)
			return
		await ctx.send("luck.lose", amount=amount)

	@command(user=False)
	@shared_cooldown(300)
	async def rob(self, ctx: Context, member: discord.Member):
		assert ctx.guild is not None
		if member.id == ctx.author.id:
			await ctx.send("rob.errors.self")
			return
		if member.bot:
			await ctx.send("rob.errors.bot")
			return

		minimum_cash = 100
		robber_bal = await self.ledger.balance(ctx.guild.id, ctx.author.id)
		if robber_bal.cash < minimum_cash:
			await ctx.send("rob.errors.robber_poor", amount=minimum_cash)
			return
		target_bal = await self.ledger.balance(ctx.guild.id, member.id)
		if target_bal.cash < minimum_cash:
			await ctx.send("rob.errors.target_poor", member=member, amount=minimum_cash)
			return

		if random_helper.randbool():
			max_steal = max(minimum_cash, target_bal.cash // 4)
			amount = random.randint(minimum_cash, min(target_bal.cash, max_steal))
			try:
				await self.ledger.transfer(ctx.guild.id, member.id, ctx.author.id, amount)
			except InsufficientFunds:
				await ctx.send("rob.errors.target_poor", member=member, amount=minimum_cash)
				return
			await ctx.send("rob.win", member=member, amount=amount)
			return

		max_fine = max(minimum_cash, robber_bal.cash // 3)
		fine = random.randint(minimum_cash, min(robber_bal.cash, max_fine))
		try:
			await self.ledger.remove_money(ctx.guild.id, ctx.author.id, fine)
		except InsufficientFunds:
			await ctx.send("rob.errors.robber_poor", amount=minimum_cash)
			return
		await ctx.send("rob.lose", member=member, amount=fine)

	@command(user=False)
	async def pay(self, ctx: Context, member: discord.Member, amount: discord.app_commands.Range[int, 1]):
		assert ctx.guild is not None
		if member == ctx.author:
			await ctx.send("pay.errors.self")
			return
		try:
			await self.ledger.transfer(ctx.guild.id, ctx.author.id, member.id, amount)
		except InsufficientFunds:
			await ctx.send("pay.errors.balance")
			return

		await ctx.send("pay.success", amount=amount, member=member)

	@command(user=False, aliases=["bal"])
	async def balance(self, ctx: Context, member: discord.Member | None):
		assert ctx.guild is not None
		target_member = member or (ctx.author if isinstance(ctx.author, discord.Member) else None)
		if not target_member:
			raise commands.BadArgument
		bal = await self.ledger.balance(ctx.guild.id, target_member.id)

		await ctx.send(
			"balance", member=target_member, cash=bal.cash, bank=bal.bank, debt=-bal.bank if bal.in_debt else None
		)

	@command(user=False)
	@shared_cooldown(3600)
	async def slots(self, ctx: Context, bet: int):
		assert ctx.guild is not None
		if bet <= 0:
			await ctx.send("slots.errors.balance")
			return

		try:
			await self.ledger.remove_money(ctx.guild.id, ctx.author.id, bet)
		except InsufficientFunds:
			await ctx.send("slots.errors.balance")
			return

		slots_choices = ["🍇", "🍉", "🍊", "🍋"]
		results = [random.choice(slots_choices) for _ in range(3)]

		if results.count(results[0]) == len(results):
			payout = bet * 2
			await self.ledger.add_money(ctx.guild.id, ctx.author.id, payout)
			await ctx.send("slots.win", results=" ".join(results), amount=payout)
		else:
			bal = await self.ledger.balance(ctx.guild.id, ctx.author.id)
			await ctx.send("slots.lose", results=" ".join(results), amount=bet, debt=-bal.bank if bal.in_debt else None)

	@command(user=False)
	async def deposit(self, ctx: Context, amount: discord.app_commands.Range[int, 1] | None = None):
		assert ctx.guild is not None
		if amount is None:  # everything in the cash wallet
			amount = (await self.ledger.balance(ctx.guild.id, ctx.author.id))["cash"]
		if amount < 1:
			await ctx.send("deposit.errors.invalid_amount")
			return
		try:
			await self.ledger.move(ctx.guild.id, ctx.author.id, amount, "cash", "bank")
		except InsufficientFunds:
			await ctx.send("deposit.errors.balance")
			return

		await ctx.send("deposit.success", amount=amount)

	@command(user=False)
	async def withdraw(self, ctx: Context, amount: discord.app_commands.Range[int, 1] | None = None):
		assert ctx.guild is not None
		if amount is None:  # everything in the bank wallet
			amount = (await self.ledger.balance(ctx.guild.id, ctx.author.id))["bank"]
		if amount < 1:
			await ctx.send("withdraw.errors.invalid_amount")
			return
		try:
			await self.ledger.move(ctx.guild.id, ctx.author.id, amount, "bank", "cash")
		except InsufficientFunds:
			await ctx.send("withdraw.errors.balance")
			return

		await ctx.send("withdraw.success", amount=amount)


class Shop(commands.Cog, name="Shop"):
	def __init__(self, client):
		self.client: Bot = client
		self.ledger = client.api.economy
		self.store = client.api.shop
		self.custom_response = custom_response.CustomResponse(client, name="shop")

	@group(user=False)
	async def shop(self, ctx: Context):
		assert ctx.guild is not None
		stored = await self.store.items(ctx.guild.id)
		if not stored:
			await ctx.send("shop.list.empty")
			return

		items = [
			{"item": ShopItem(i.name, i.price, i.description, role)}
			for i in stored
			if (role := ctx.guild.get_role(i.role_id))
		]
		(message,) = await self.custom_response.get_list("shop.list.show", ctx, items)
		await ctx.send(**message)

	@shop.command()
	async def buy(self, ctx: Context, item_name: str):
		assert ctx.guild is not None
		assert isinstance(ctx.author, discord.Member)
		stored = await self.store.get(ctx.guild.id, item_name)
		if not stored:
			await ctx.send("shop.buy.errors.not_found")
			return

		role = ctx.guild.get_role(stored.role_id)
		item = ShopItem(stored.name, stored.price, stored.description, role)
		if not item.raw_role:
			await ctx.send("shop.buy.errors.role_not_found")
			return

		try:
			await self.ledger.remove_money(ctx.guild.id, ctx.author.id, item.price)
		except InsufficientFunds:
			await ctx.send("shop.buy.errors.balance")
			return

		try:
			await ctx.author.add_roles(item.raw_role)
		except discord.HTTPException:
			try:
				await self.ledger.add_money(ctx.guild.id, ctx.author.id, item.price)
			except Exception:
				logger.exception(f"Refund of {item.price} to {ctx.author.id} in {ctx.guild.id} failed")
			await ctx.send("shop.buy.errors.role_failed", item=item)
			return

		await ctx.send("shop.buy.success", item=item)

	@shop.command()
	@app_commands.checks.has_permissions(manage_guild=True, manage_roles=True)
	@commands.has_permissions(manage_guild=True, manage_roles=True)
	async def set_item(self, ctx: Context, item_name: str, price: int, description: str, role: discord.Role):
		assert ctx.guild is not None
		assert isinstance(ctx.author, discord.Member)
		if ctx.author.top_role.position <= role.position:
			await ctx.send("shop.set.errors.role_higher")
			return

		try:
			await self.store.add(
				ctx.guild.id,
				StoredShopItem(
					name=item_name, description=description, price=price, role_id=role.id, creator_id=ctx.author.id
				),
			)
		except ApiError as exc:
			if exc.code is ErrorCode.SHOP_ITEM_TAKEN:
				await ctx.send("shop.set.errors.already_item")
				return
			if exc.code is ErrorCode.SHOP_LIMIT:
				await ctx.send("shop.set.errors.limit")
				return
			raise

		item = ShopItem(item_name, price, description, role)
		await ctx.send("shop.set.success", item=item)

	@shop.command()
	@app_commands.checks.has_permissions(manage_guild=True)
	@commands.has_permissions(manage_guild=True)
	async def remove_item(self, ctx: Context, item_name: str):
		assert ctx.guild is not None
		assert isinstance(ctx.author, discord.Member)
		stored = await self.store.get(ctx.guild.id, item_name)
		if not stored:
			await ctx.send("shop.remove.errors.not_found")
			return

		role = ctx.guild.get_role(stored.role_id)
		item = ShopItem(stored.name, stored.price, stored.description, role)
		if item.raw_role and ctx.author.top_role.position <= item.raw_role.position:
			await ctx.send("shop.remove.errors.role_higher")
			return

		await self.store.remove(ctx.guild.id, item.name)
		await ctx.send("shop.remove.success", item=item)


async def setup(client: Bot):
	await client.add_cog(Economy(client))
	await client.add_cog(Shop(client))
