import assert from 'node:assert/strict'
import { test } from 'node:test'
import { mergeTranslation } from './mergeTranslation.ts'

test('takes only texts from the translation', () => {
    const english = {
        msg: {
            content: 'Hello {user}',
            ephemeral: true,
            botResponse: 'mod.warn.response',
            components: [{ type: 'button', custom_id: 'x:{id}', label: 'Join' }],
            embeds: [{ color: 1, fields: [{ name: 'A', inline: true }, { name: 'B', inline: false }] }],
        },
        other: { content: 'Bye' },
    }
    const hungarian = {
        msg: {
            content: 'Szia {user}',
            ephemeral: 'igaz',
            botResponse: 'mod.figyelmeztet',
            components: [{ type: 'gomb', custom_id: 'y', label: 'Belépés' }],
            embeds: [{ color: 2, fields: [{ name: '', inline: false }, { name: 'B2' }, { name: 'extra' }] }],
        },
        stale: { content: 'Régi' },
    }

    assert.deepEqual(mergeTranslation(english, hungarian), {
        msg: {
            content: 'Szia {user}',
            ephemeral: true,
            botResponse: 'mod.warn.response',
            components: [{ type: 'button', custom_id: 'x:{id}', label: 'Belépés' }],
            embeds: [{ color: 1, fields: [{ name: 'A', inline: true }, { name: 'B2', inline: false }] }],
        },
        other: { content: 'Bye' },
    })
})
