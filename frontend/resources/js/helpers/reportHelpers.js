export function formatPct(value) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) {
        return '—'
    }
    return `${Number(value).toFixed(1)}%`
}

export function formatNumber(value) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) {
        return '—'
    }
    return new Intl.NumberFormat('ru-RU').format(Number(value))
}

export function formatDuration(value) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) {
        return '—'
    }
    const total = Math.max(0, Math.round(Number(value)))
    const hours = Math.floor(total / 3600)
    const minutes = Math.floor((total % 3600) / 60)
    const seconds = total % 60
    if (hours > 0) {
        return `${hours}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`
    }
    return `${minutes}:${String(seconds).padStart(2, '0')}`
}

export function severityKey(score) {
    if (score === null || score === undefined) {
        return 'unscored'
    }
    if (Number(score) <= 0) {
        return 'positive'
    }
    if (Number(score) <= 3) {
        return 'low'
    }
    if (Number(score) <= 5) {
        return 'medium'
    }
    if (Number(score) <= 8) {
        return 'high'
    }
    return 'critical'
}

export function severityColor(score) {
    switch (severityKey(score)) {
        case 'positive':
            return 'success'
        case 'low':
            return 'info'
        case 'medium':
            return 'warning'
        case 'high':
            return 'deep-orange'
        case 'critical':
            return 'error'
        default:
            return 'grey'
    }
}

export function qualityColor(value) {
    if (value === null || value === undefined) {
        return 'grey'
    }
    const score = Number(value)
    if (score >= 90) {
        return 'success'
    }
    if (score >= 75) {
        return 'info'
    }
    if (score >= 50) {
        return 'warning'
    }
    return 'error'
}

