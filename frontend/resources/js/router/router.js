import { createRouter, createWebHashHistory } from 'vue-router'
import CallsPage from '../../components/router/CallsPage.vue'
import SearchPage from '../../components/router/SearchPage.vue'
import ChartPage from '../../components/router/ChartPage.vue'
import DashboardPage from '../../components/router/DashboardPage.vue'
import DictionariesPage from '../../components/router/DictionariesPage.vue'
import VirtualNumbersPage from '../../components/router/VirtualNumbersPage.vue'
import SettingsPage from '../../components/router/SettingsPage.vue'
import SchedulerPage from '../../components/router/SchedulerPage.vue'
import LogsPage from '../../components/router/LogsPage.vue'
import WorkersPage from '../../components/router/WorkersPage.vue'


const routes = [
    {
        path: '/',
        component: DashboardPage,
        name: 'dashboard'
    }, {
        path: '/calls',
        component: CallsPage,
        name: 'calls'
    },
    {
        path: '/search',
        component: SearchPage,
        name: 'search'
    },
    {
        path: '/charts',
        component: ChartPage,
        name: 'charts'
    },
    {
        path: '/virtual-numbers',
        component: VirtualNumbersPage,
        name: 'numbers'
    },
    {
        path: '/dictionaries',
        component: DictionariesPage,
        name: 'dictionaries'
    },
    {
        path: '/settings',
        component: SettingsPage,
        name: 'settings',
        redirect: { name: 'settings.scheduler' },
        children: [
            {
                path: 'scheduler',
                component: SchedulerPage,
                name: 'settings.scheduler'
            },
            {
                path: 'logs',
                component: LogsPage,
                name: 'settings.logs'
            },
            {
                path: 'workers',
                component: WorkersPage,
                name: 'settings.workers'
            }
        ]
    }

]

const router = createRouter({
    history: createWebHashHistory(),
    routes // short for `routes: routes`
})

export default router
