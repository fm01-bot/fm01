/** Text values the code reads, not people: always English. Bot keys as in `core/locale.py`, then the site's own. */
const FIXED_KEYS = new Set([
    'type', 'style', 'custom_id', 'url', 'icon_url', 'timestamp', 'color', 'accent_color', 'allowed_mentions',
    'avatar', 'botResponse', 'botList',
])

/**
 * `source` (the English file) with `translation`'s non-empty texts wherever `source` has text.
 *
 * Weblate leaves untranslated strings out, so a translation is often partial. Structure, booleans
 * and numbers, `FIXED_KEYS` and anything the translation lacks always come from `source`. Same rule as
 * `merge_translation` in the bot's `core/locale.py`.
 */
export function mergeTranslation<T>(source: T, translation: unknown): T {
    if (Array.isArray(source)) {
        const translated = Array.isArray(translation) ? translation : []
        return source.map((value, i) => mergeTranslation(value, translated[i])) as T
    }
    if (typeof source === 'object' && source !== null) {
        const translated = typeof translation === 'object' && translation !== null && !Array.isArray(translation)
            ? (translation as Record<string, unknown>)
            : {}
        return Object.fromEntries(
            Object.entries(source).map(([key, value]) => [
                key,
                FIXED_KEYS.has(key) ? value : mergeTranslation(value, translated[key]),
            ]),
        ) as T
    }
    if (typeof source === 'string' && typeof translation === 'string' && translation) return translation as T
    return source
}
