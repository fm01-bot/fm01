import en from '@shared/localization/website/en.json'
import { mergeTranslation } from '@/_lib/functions/mergeTranslation'

const dictionaries = {
    en: async () => en,
    hu: () => import('@shared/localization/website/hu.json').then((module) => mergeTranslation(en, module.default)),
}

export type Locale = keyof typeof dictionaries

export const hasLocale = (locale: string): locale is Locale =>
    Object.hasOwn(dictionaries, locale)

export const getDictionary = async (locale: Locale) => dictionaries[locale]()
