export default {
    loading: false,
    authenticated: false,
    user: null,
    theme: localStorage.getItem('theme') ?? 'light',
    dashboards: [],
    notifications: [],
    title: null,
    isAdmin: false,
    isModerator: false,
    searches: [],
    activeSearch: null,
    calls: null,
    activeCall: null,
    activeRecord: {
        playing: false,
        duration: 0,
        url: null
    },
    config: null,
    speech: {
        health: false,
        dictionaries: [],
        terms: []
    }
}
