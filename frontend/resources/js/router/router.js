import { createRouter, createWebHashHistory } from 'vue-router'
import CallsPage from '../../components/router/CallsPage.vue'
import SearchPage from '../../components/router/SearchPage.vue'
import ChartPage from '../../components/router/ChartPage.vue'
import DashboardPage from '../../components/router/DashboardPage.vue'
import AnalyticsPage from '../../components/router/AnalyticsPage.vue'
import DictionariesPage from '../../components/router/DictionariesPage.vue'
import TermsPage from '../../components/router/TermsPage.vue'
import ReportsPage from '../../components/router/ReportsPage.vue'
import VirtualNumbersPage from '../../components/router/VirtualNumbersPage.vue'
import SettingsPage from '../../components/router/SettingsPage.vue'
import SchedulerPage from '../../components/router/SchedulerPage.vue'
import LogsPage from '../../components/router/LogsPage.vue'
import WorkersPage from '../../components/router/WorkersPage.vue'
import NotificationsPage from '../../components/router/NotificationsPage.vue'
import UsersPage from '../../components/router/UsersPage.vue'
import WebhooksPage from '../../components/router/WebhooksPage.vue'
import store from '../store/store.js'


const routes = [
    {
        path: '/',
        component: AnalyticsPage,
        name: 'analytics'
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
        path: '/reports',
        component: ReportsPage,
        name: 'reports'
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
        path: '/terms',
        component: TermsPage,
        name: 'terms'
    },
    {
        path: '/webhooks',
        component: WebhooksPage,
        name: 'webhooks'
    },
    {
        path: '/settings',
        component: SettingsPage,
        name: 'settings',
        redirect: { name: 'settings.scheduler' },
        meta: { requiresAdmin: true },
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
            },
            {
                path: 'notifications',
                component: NotificationsPage,
                name: 'settings.notifications'
            },
            {
                path: 'users',
                component: UsersPage,
                name: 'settings.users'
            }
        ]
    }

]

const router = createRouter({
    history: createWebHashHistory(),
    routes // short for `routes: routes`
})

router.beforeEach(async (to) => {
    if (!to.meta.requiresAdmin) {
        return true
    }
    if (!store.getters['isAuthenticated']) {
        await store.dispatch('checkAuth')
    }
    if (!store.getters['isAuthenticated']) {
        return { name: 'dashboard' }
    }
    if (!store.getters['isAdmin']) {
        return { name: 'dashboard' }
    }
    return true
})

export default router
