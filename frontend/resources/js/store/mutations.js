import state from '@/store/state.js'

export default {
    setLoading(state, loading) {
        state.loading = loading
    },
    setAuthenticated(state, authenticated) {
        state.authenticated = authenticated
    },
    setUser(state, user) {
        state.user = user
    },
    setTheme(state, theme) {
        localStorage.setItem('theme', theme)
        state.theme = theme
    },
    setIsAdmin(state, isAdmin) {
        state.isAdmin = isAdmin
    },
    setIsModerator(state, isModerator) {
        state.isModerator = isModerator
    },
    addNotification(state, notification) {
        state.notifications.push(notification)
    },
    removeNotification(state) {
        state.notifications = state.notifications.filter(n => n.active === true)
    },
    setTitle(state, title) {
        state.title = title
    },
    setDashboards(state, db) {
        state.dashboards = db
    },
    addDashboard(state, db) {
        const existing = state.dashboards.findIndex(d => d.id === db.id)
        if (existing > -1) {
            state.dashboards[existing] = db
        } else {
            console.log('add db')
            state.dashboards.push(db)
        }
    },
    deleteDashboard(id) {
        state.dashboards = state.dashboards.filter(d => d.id !== id)
    },
    setConfig(state, config) {
        state.config = config
    },
    setSearches(state, searches) {
        state.searches = searches
    },
    addSearch(state, search) {
        const existing = state.searches.findIndex(s => s.id === search.id)
        if (existing > -1) {
            state.searches[existing] = search
        } else {
            state.searches.push(search)
        }
    },
    deleteSearch(state, id) {
        state.searches = state.searches.filter(search => search.id !== id)
    },
    setActiveSearch(state, search) {
        state.activeSearch = search
    },
    setCalls(state, calls) {
        state.calls = calls
    },
    setCallSpeechStatus(state, { id, status }) {
        const apply = (rows) => {
            if (!Array.isArray(rows)) {
                return false
            }
            for (const row of rows) {
                if (row.id === id) {
                    row.speech_status = status
                    return true
                }
                if (apply(row.related)) {
                    return true
                }
            }
            return false
        }
        if (state.calls && state.calls.data) {
            apply(state.calls.data)
        }
        if (state.activeCall && state.activeCall.id === id) {
            state.activeCall.speech_status = status
        }
    },
    setActiveCall(state, call) {
        state.activeCall = call
    },
    setActiveRecord(state, { playing, duration, url }) {
        state.activeRecord = { playing, duration, url }
    },
    setRecordPlayStatus(state, status) {
        state.activeRecord.playing = status
    },
    setRecordDuration(state, duration) {
        state.activeRecord.duration = duration
    },
    setRecordUrl(state, url) {
        state.activeRecord.url = url
    },
    setDictionaries(state, d) {
        state.speech.dictionaries = d
    },
    addDictionary(state, d) {
        const index = state.speech.dictionaries.findIndex(_d => _d.id === d.id)
        if (index > -1) {
            state.speech.dictionaries[index] = d
        } else {
            state.speech.dictionaries.push(d)
        }
    },
    deleteDictionary(state, id) {
        state.speech.dictionaries = state.speech.dictionaries.filter(d => d.id !== id)
    },
    setTerms(state, terms) {
        state.speech.terms = terms
    },
    addTerm(state, term) {
        const index = state.speech.terms.findIndex(item => item.id === term.id)
        if (index > -1) {
            state.speech.terms[index] = term
        } else {
            state.speech.terms.push(term)
        }
    },
    deleteTerm(state, id) {
        state.speech.terms = state.speech.terms.filter(item => item.id !== id)
    }
}
