import axios from 'axios'

window.axios = axios
window.axios.defaults.headers.common['X-Requested-With'] = 'XMLHttpRequest'

const ADMIN = '/admin/'
const USER = '/user/'

export default {
    async checkAuth({ commit }) {
        commit('setLoading', true)
        const url = '/auth/check'
        await axios.get(url).then(res => {
            commit('setAuthenticated', res?.data?.authenticated)
            commit('setUser', res?.data?.user)
            commit('setIsAdmin', res?.data?.user.is_admin)
            commit('setIsModerator', res?.data?.user.is_moderator)
        }).catch(e => {
            commit('setAuthenticated', false)
            commit('setUser', null)
            commit('setIsAdmin', false)
            commit('setIsModerator', false)
        }).finally(() => {
            commit('setLoading', false)
        })
    },
    async logIn({ commit }, { username, password, remember }) {
        commit('setLoading', true)
        const res = await axios.post('/auth/login', { username, password, remember }).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            commit('setAuthenticated', true)
            commit('setUser', res?.data?.user)
            commit('setIsAdmin', res?.data?.user.is_admin)
            commit('setIsModerator', res?.data?.user.is_moderator)
        }
    },
    async logout({ commit }) {
        commit('setLoading', true)
        const res = await axios.get('/auth/logout').finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            commit('setAuthenticated', false)
            commit('setUser', null)
        }
    },
    /** SEARCHES **/
    async getConfig({ commit }) {
        commit('setLoading', true)
        const res = await axios.get(`${ADMIN}search/config`).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            commit('setConfig', res.data)
        }
    },
    async getUserSearches({ commit }) {
        commit('setLoading', true)
        const res = await axios.get(`${ADMIN}search`).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            commit('setSearches', res.data)
        }
    },
    async addSearch({ commit }, data) {
        commit('setLoading', true)
        const res = await axios.post(`${ADMIN}search`, data).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            commit('addSearch', res.data)
            return res.data
        }
    },
    async updateSearch({ commit }, data) {
        commit('setLoading', true)
        const res = await axios.put(`${ADMIN}search/${data.id}`, data).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            commit('addSearch', res.data)
            return res.data
        }
    },
    async deleteSearch({ commit }, id) {
        commit('setLoading', true)
        const res = await axios.delete(`${ADMIN}search/${id}`).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            commit('deleteSearch', id)
        }
    },
    /** EMPLOYEES **/
    async getEmployees({ commit }, data) {
        commit('setLoading', true)
        const res = await axios.post(`${ADMIN}employees`, data).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            return res.data
        }
    },
    async searchEmployees({ commit }, filters) {
        commit('setLoading', true)
        const data = {
            ...{
                page: 1,
                limit: 50
            }, ...{ filters }
        }
        const res = await axios.post(`${ADMIN}employees`, data).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            return res.data.data
        }
    },
    /** CALLS */
    async loadCalls({ commit }, data) {
        commit('setLoading', true)
        const res = await axios.post(`${ADMIN}calls`, data).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            commit('setCalls', res.data)
            return res.data
        }
    },
    async saveCall({ commit }, data) {
        commit('setLoading', true)
        const res = await axios.post(`${ADMIN}calls/${data.id}`, data).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            return res.data
        }
    },
    async getChartData({ commit }, data) {
        commit('setLoading', true)
        const res = await axios.post(`${ADMIN}charts`, data).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            return res.data
        }
    },
    async downloadStat({ commit }, filter) {
        commit('setLoading', true)
        const res = await axios.post(`${ADMIN}calls/download`, filter, {
            responseType: 'blob'
        }).then((response) => {
            // create file link in browser's memory
            const href = URL.createObjectURL(response.data)
            // create "a" HTML element with href to file & click
            const link = document.createElement('a')
            link.href = href
            link.setAttribute('download', 'calls.xlsx') //or any other extension
            document.body.appendChild(link)
            link.click()
            // clean up "a" element & remove ObjectURL
            document.body.removeChild(link)
            URL.revokeObjectURL(href)
        })
            .finally(() => {
                commit('setLoading', false)
            })
        if (res) {
            return res.data
        }
    },
    /** DASHBOARDS **/
    async getDashboards({ commit }) {
        commit('setLoading', true)
        const res = await axios.get(`${ADMIN}dashboards`).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            commit('setDashboards', res.data)
            return res.data
        }
    },
    async addDashboard({ commit }, data) {
        commit('setLoading', true)
        const res = await axios.post(`${ADMIN}dashboards`, data).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            commit('addDashboard', res.data)
            return res.data
        }
    },
    async updateDashboard({ commit }, data) {
        commit('setLoading', true)
        const res = await axios.put(`${ADMIN}dashboards/${data.id}`, data).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            commit('addDashboard', res.data)
            return res.data
        }
    },
    async deleteDashboard({ commit }, id) {
        commit('setLoading', true)
        const res = await axios.delete(`${ADMIN}dashboards/${id}`).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            commit('deleteDashboard', id)
            return res.data
        }
    },
    /** PANELS*/
    async addPanel({ commit, dispatch }, data) {
        commit('setLoading', true)
        const res = await axios.post(`${ADMIN}panels`, data).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            dispatch('getDashboards')
            return res.data
        }
    },
    async updatePanel({ commit, dispatch }, data) {
        commit('setLoading', true)
        const res = await axios.put(`${ADMIN}panels/${data.id}`, data).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            dispatch('getDashboards')
            return res.data
        }
    },
    async deletePanel({ commit, dispatch }, id) {
        commit('setLoading', true)
        const res = await axios.delete(`${ADMIN}panels/${id}`).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            dispatch('getDashboards')
            return res.data
        }
    },
    /**
     * SPEECH ANALYZER
     */
    async getSpeechHealth({ state }) {
        const res = await axios.get(`${ADMIN}speech/health`)
        if (res) {
            state.speech.health = res.data.success
            return res.data
        }
    },
    async getSpeechConversation({ state }, id) {
        const res = await axios.get(`${ADMIN}speech/conversations/${id}`)
        if (res) {
            return res.data
        }
    },
    async analyzeConversation({ state }, id) {
        const res = await axios.put(`${ADMIN}speech/conversations/${id}`)
        if (res) {
            return res.data
        }
    },
    async getDictionaries({ commit }) {
        commit('setLoading', true)
        const res = await axios.get(`${ADMIN}speech/dictionaries`).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            if (res.data.success) {
                commit('setDictionaries', res.data.data)
            }
            return res.data
        }
    },
    async getDictionary({ commit }, id) {
        const res = await axios.get(`${ADMIN}speech/dictionaries/${id}`).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            return res.data
        }
    },
    async addDictionary({ commit }, data) {
        const res = await axios.post(`${ADMIN}speech/dictionaries`, data).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            if (res.data.success) {
                commit('addDictionary', res.data.data)
                return res.data
            }

        }
    },
    async patchDictionary({ commit }, data) {
        const res = await axios.patch(`${ADMIN}speech/dictionaries/${data.id}`, data).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            if (res.data.success) {
                commit('addDictionary', res.data.data)
                return res.data
            }

        }
    },
    async deleteDictionary({ commit }, id) {
        const res = await axios.delete(`${ADMIN}speech/dictionaries/${id}`).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            if (res.data.success) {
                commit('deleteDictionary', id)
            }
            return res.data
        }
    },

    /**
     * VIRTUAL NUMBERS
     */
    async getVirtualNumbers({ commit }) {
        const res = await axios.get(`${ADMIN}numbers`).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            return res.data
        }
    },

    /**
     * SCENARIO OPERATIONS
     */
    async updateScenarioOperation({ commit }, data) {
        const res = await axios.post(`${ADMIN}operations/${data.id}`, data).finally(() => {
            commit('setLoading', false)
        })
        if (res) {
            if (res) {
                return res.data
            }
        }
    }


}
