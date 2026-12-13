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
        const index = state.speech.dictionaries.findIndex(_d => d.id === d.id)
        if (index > -1) {
            state.speech.dictionaries[index] = d
        } else {
            state.speech.dictionaries.push(d)
        }
    },
    deleteDictionary(state, id) {
        state.speech.dictionaries = state.speech.dictionaries.filter(d => d.id !== id)
    }
}
