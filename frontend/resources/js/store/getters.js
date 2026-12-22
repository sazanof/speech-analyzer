export default {
    isLoading(state) {
        return state.loading
    },
    isAuthenticated(state) {
        return state.authenticated
    },
    getUser(state) {
        return state.user
    },
    isAdmin(state) {
        return state.isAdmin
    },
    isModerator(state) {
        return state.isModerator
    },
    getTheme(state) {
        return state.theme
    },
    getNotifications(state) {
        return state.notifications
    },
    getTitle(state) {
        return state.title
    },
    getSearches(state) {
        return state.searches
    },
    getConfig(state) {
        return state.config
    },
    getDashboards(state) {
        return state.dashboards
    },
    getActiveSearch(state) {
        return state.activeSearch
    },
    getCalls(state) {
        return state.calls
    },
    getActiveRecord(state) {
        return state.activeRecord
    },
    getActiveCall(state) {
        return state.activeCall
    },
    isSpeechRunning(state) {
        return state.speech.health
    },
    getDictionaries(state) {
        return state.speech.dictionaries
    },
    getTerms(state) {
        return state.speech.terms
    }
}
