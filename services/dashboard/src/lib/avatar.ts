const CDN = "https://cdn.discordapp.com";

export function avatarUrl(user: { id: string; avatar?: string | null }): string {
  if (user.avatar) return `${CDN}/avatars/${user.id}/${user.avatar}.png?size=64`;
  // Discord picks one of six default avatars from the timestamp part of the ID.
  const index = /^\d+$/.test(user.id) ? Number((BigInt(user.id) >> BigInt(22)) % BigInt(6)) : 0;
  return `${CDN}/embed/avatars/${index}.png`;
}

export function guildIconUrl(id: string, icon: string, size = 128): string {
  return `${CDN}/icons/${id}/${icon}.png?size=${size}`;
}

export function customEmojiUrl(id: string, animated = false): string {
  return `${CDN}/emojis/${id}.${animated ? "gif" : "png"}?size=48`;
}
