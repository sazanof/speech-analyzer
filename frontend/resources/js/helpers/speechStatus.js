/**
 * Статусы пайплайна распознавания/анализа.
 *
 * Ключи приходят с бэкенда (speech-analyzer), подписи берутся из ru.json.
 */
export const SPEECH_STATUS_META = {
    not_queued: {
        label: 'Speech not queued',
        color: 'grey',
        icon: 'mdi-voice-off',
        busy: false
    },
    new: {
        label: 'Speech queued',
        color: 'blue-grey',
        icon: 'mdi-clock-outline',
        busy: true
    },
    recognizing: {
        label: 'Recognizing',
        color: 'orange',
        icon: 'mdi-waveform',
        busy: true
    },
    transcribed: {
        label: 'Transcribed',
        color: 'teal',
        icon: 'mdi-text',
        busy: false
    },
    analyzing: {
        label: 'Analyzing',
        color: 'indigo',
        icon: 'mdi-magnify',
        busy: true
    },
    reanalyze_pending: {
        label: 'Reanalysis queued',
        color: 'amber-darken-2',
        icon: 'mdi-restore',
        busy: true
    },
    reanalyzing: {
        label: 'Reanalysis in progress',
        color: 'deep-orange',
        icon: 'mdi-restore',
        busy: true
    },
    ready: {
        label: 'Ready',
        color: 'success',
        icon: 'mdi-check-circle',
        busy: false
    },
    failed: {
        label: 'Speech failed',
        color: 'error',
        icon: 'mdi-alert-circle',
        busy: false
    },
    unknown: {
        label: 'Unknown',
        color: 'grey',
        icon: 'mdi-help-circle',
        busy: false
    }
}

export function speechStatusMeta(status) {
    return SPEECH_STATUS_META[status] || SPEECH_STATUS_META.unknown
}

/** Статус, при котором переанализ ещё не завершён. */
export function isSpeechBusy(status) {
    return speechStatusMeta(status).busy
}
