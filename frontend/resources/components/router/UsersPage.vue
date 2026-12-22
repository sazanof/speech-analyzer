<script>
import axios from 'axios'
import PageActions from '../chunks/PageActions.vue'
import {
    createErrorNotification,
    createSuccessNotification
} from '../../js/helpers/notificationHelper.js'

export default {
    name: 'UsersPage',
    components: { PageActions },
    data() {
        return {
            users: [],
            total: 0,
            page: 1,
            lastPage: 1,
            limit: 25,
            searchText: '',
            term: '',
            role: 'all',
            includeDeleted: false,
            loading: false,
            sync: null,
            syncLoading: false,
            syncTimer: null,
            searchTimer: null
        }
    },
    computed: {
        currentUserId() {
            return this.$store.getters['getUser']?.id ?? null
        },
        ldapConfigured() {
            return this.sync?.configured === true
        },
        syncRunning() {
            return this.sync?.running === true
        },
        lastRun() {
            return this.sync?.last_run || null
        },
        syncSummary() {
            const output = this.lastRun?.output
            if (!output) {
                return null
            }
            try {
                return typeof output === 'string' ? JSON.parse(output) : output
            } catch {
                return null
            }
        },
        roleOptions() {
            return [
                { title: this.$t('All'), value: 'all' },
                { title: this.$t('Managers'), value: 'moderator' },
                { title: this.$t('Super admins'), value: 'admin' },
                { title: this.$t('No access'), value: 'user' }
            ]
        }
    },
    async created() {
        this.$store.commit('setTitle', this.$t('Users'))
        await Promise.all([ this.load(), this.loadSync() ])
        if (this.syncRunning) {
            this.startSyncPolling()
        }
    },
    unmounted() {
        clearTimeout(this.searchTimer)
        this.stopSyncPolling()
    },
    methods: {
        async load() {
            this.loading = true
            try {
                const response = await axios.get('/admin/users', {
                    params: {
                        page: this.page,
                        limit: this.limit,
                        term: this.term || undefined,
                        role: this.role === 'all' ? undefined : this.role,
                        include_deleted: this.includeDeleted
                    }
                })
                this.users = response.data.data || []
                this.total = response.data.total || 0
                this.lastPage = response.data.last_page || 1
            } catch (e) {
                this.$store.commit(
                    'addNotification',
                    createErrorNotification(
                        e.response?.data?.message || this.$t('Failed to load users')
                    )
                )
            } finally {
                this.loading = false
            }
        },
        async loadSync() {
            try {
                const response = await axios.get('/admin/users/sync')
                this.sync = response.data
            } catch {
                this.sync = null
            }
        },
        onSearch(value) {
            clearTimeout(this.searchTimer)
            this.searchTimer = setTimeout(() => {
                this.term = value || ''
                this.page = 1
                this.load()
            }, 400)
        },
        onRoleChange(value) {
            this.role = value
            this.page = 1
            this.load()
        },
        onDeletedChange(value) {
            this.includeDeleted = value
            this.page = 1
            this.load()
        },
        onPage(value) {
            this.page = value
            this.load()
        },
        isProtected(user) {
            return user.is_local_admin || user.id === this.currentUserId
        },
        async updateRole(user, field, value) {
            try {
                const response = await axios.patch(`/admin/users/${user.id}`, {
                    [field]: value
                })
                const index = this.users.findIndex(item => item.id === user.id)
                if (index > -1) {
                    this.users[index] = response.data
                }
            } catch (e) {
                this.$store.commit(
                    'addNotification',
                    createErrorNotification(
                        e.response?.data?.message || this.$t('Error')
                    )
                )
                await this.load()
            }
        },
        async restoreUser(user) {
            try {
                await axios.post(`/admin/users/${user.id}/restore`)
                this.$store.commit('addNotification', createSuccessNotification(this.$t('User is restored')))
                await this.load()
            } catch (e) {
                this.$store.commit(
                    'addNotification',
                    createErrorNotification(
                        e.response?.data?.message || this.$t('Error')
                    )
                )
            }
        },
        async startSync() {
            this.syncLoading = true
            try {
                await axios.post('/admin/users/sync')
                this.$store.commit('addNotification', createSuccessNotification(this.$t('LDAP sync started')))
                await this.loadSync()
                if (this.syncRunning) {
                    this.startSyncPolling()
                } else {
                    await this.finishSync()
                }
            } catch (e) {
                this.syncLoading = false
                this.$store.commit(
                    'addNotification',
                    createErrorNotification(
                        e.response?.data?.message || this.$t('Run failed')
                    )
                )
            }
        },
        startSyncPolling() {
            this.stopSyncPolling()
            this.syncTimer = setInterval(this.pollSync, 2000)
        },
        stopSyncPolling() {
            if (this.syncTimer) {
                clearInterval(this.syncTimer)
                this.syncTimer = null
            }
        },
        async pollSync() {
            await this.loadSync()
            if (this.syncRunning) {
                return
            }
            await this.finishSync()
        },
        async finishSync() {
            this.stopSyncPolling()
            this.syncLoading = false
            await this.load()
            if (this.lastRun?.status === 'success') {
                this.$store.commit('addNotification', createSuccessNotification(this.$t('LDAP sync finished')))
            } else {
                this.$store.commit(
                    'addNotification',
                    createErrorNotification(
                        this.lastRun?.error || this.$t('LDAP sync failed')
                    )
                )
            }
        },
        userName(user) {
            const name = [ user.lastname, user.firstname ].filter(Boolean).join(' ')
            return name || user.username
        },
        statusColor(status) {
            if (status === 'success') {
                return 'success'
            }
            if (status === 'failed') {
                return 'error'
            }
            if (status === 'running') {
                return 'info'
            }
            return 'grey'
        },
        formatDate(value) {
            if (!value) {
                return '—'
            }
            const date = new Date(value)
            return isNaN(date.getTime()) ? value : date.toLocaleString('ru-RU')
        }
    }
}
</script>

<template>
    <VSheet>
        <PageActions>
            <VBtn
                prepend-icon="mdi-refresh"
                :text="$t('Refresh')"
                :loading="loading"
                @click="load" />
            <VBtn
                class="ml-2"
                prepend-icon="mdi-account-sync"
                :text="$t('Sync with LDAP')"
                variant="tonal"
                :loading="syncLoading"
                :disabled="!ldapConfigured || syncRunning"
                @click="startSync" />
        </PageActions>

        <VAlert
            v-if="sync && !ldapConfigured"
            type="warning"
            variant="tonal"
            class="mb-4">
            {{ $t('LDAP is not configured in environment variables') }}
        </VAlert>

        <VAlert
            v-if="lastRun"
            :color="statusColor(lastRun.status)"
            variant="tonal"
            density="compact"
            class="mb-4">
            <div class="d-flex flex-wrap align-center ga-2">
                <VIcon :icon="lastRun.status === 'success' ? 'mdi-check-circle' : 'mdi-alert-circle'" />
                <strong>{{ $t('Last LDAP sync') }}:</strong>
                <span>{{ formatDate(lastRun.started_at) }}</span>
                <VChip
                    size="small"
                    :color="statusColor(lastRun.status)"
                    variant="tonal">
                    {{ lastRun.status }}
                </VChip>
                <template v-if="syncSummary">
                    <VChip size="small" prepend-icon="mdi-plus">{{ $t('Created') }}: {{ syncSummary.created }}</VChip>
                    <VChip size="small" prepend-icon="mdi-pencil">{{ $t('Updated') }}: {{ syncSummary.updated }}</VChip>
                    <VChip size="small" prepend-icon="mdi-account-off">{{ $t('Deactivated') }}: {{ syncSummary.deactivated }}</VChip>
                </template>
                <span v-if="lastRun.error" class="text-error">{{ lastRun.error }}</span>
            </div>
        </VAlert>

        <VRow class="mb-2">
            <VCol cols="12" md="4">
                <VTextField
                    v-model="searchText"
                    :label="$t('Search')"
                    prepend-inner-icon="mdi-magnify"
                    clearable
                    @update:model-value="onSearch" />
            </VCol>
            <VCol cols="12" md="3">
                <VSelect
                    v-model="role"
                    :items="roleOptions"
                    :label="$t('Role')"
                    item-title="title"
                    item-value="value"
                    @update:model-value="onRoleChange" />
            </VCol>
            <VCol cols="12" md="3" class="d-flex align-center">
                <VSwitch
                    v-model="includeDeleted"
                    :label="$t('Show disabled')"
                    @update:model-value="onDeletedChange" />
            </VCol>
            <VCol cols="12" md="2" class="d-flex align-center justify-end">
                <span class="text-caption opacity-70">{{ $t('Total') }}: {{ total }}</span>
            </VCol>
        </VRow>

        <VTable density="compact">
            <thead>
                <tr>
                    <th>{{ $t('User') }}</th>
                    <th>{{ $t('Login') }}</th>
                    <th>E-mail</th>
                    <th>{{ $t('Departments') }}</th>
                    <th>{{ $t('Position') }}</th>
                    <th class="text-center">{{ $t('Manager') }}</th>
                    <th class="text-center">{{ $t('Super admin') }}</th>
                    <th>{{ $t('Status') }}</th>
                </tr>
            </thead>
            <tbody>
                <tr v-for="user in users" :key="user.id">
                    <td>
                        {{ userName(user) }}
                        <VChip
                            v-if="user.is_local_admin"
                            size="x-small"
                            class="ml-1"
                            variant="tonal">
                            {{ $t('Local admin') }}
                        </VChip>
                    </td>
                    <td>{{ user.username }}</td>
                    <td>{{ user.email || '—' }}</td>
                    <td>{{ user.department || '—' }}</td>
                    <td>{{ user.position || '—' }}</td>
                    <td class="text-center">
                        <VSwitch
                            :model-value="user.is_moderator"
                            density="compact"
                            hide-details
                            :disabled="isProtected(user) || user.deleted"
                            @update:model-value="value => updateRole(user, 'is_moderator', value)" />
                    </td>
                    <td class="text-center">
                        <VSwitch
                            :model-value="user.is_admin"
                            density="compact"
                            hide-details
                            :disabled="isProtected(user) || user.deleted"
                            @update:model-value="value => updateRole(user, 'is_admin', value)" />
                    </td>
                    <td>
                        <div class="d-flex align-center ga-2">
                            <VChip
                                size="small"
                                :color="user.deleted ? 'grey' : 'success'"
                                variant="tonal">
                                {{ user.deleted ? $t('Disabled') : $t('Active user') }}
                            </VChip>
                            <VBtn
                                v-if="user.deleted"
                                size="small"
                                variant="text"
                                prepend-icon="mdi-account-reactivate"
                                :text="$t('Restore')"
                                @click="restoreUser(user)" />
                        </div>
                    </td>
                </tr>
                <tr v-if="users.length === 0">
                    <td colspan="8" class="text-center text-medium-emphasis">
                        {{ $t('No records') }}
                    </td>
                </tr>
            </tbody>
        </VTable>

        <div class="d-flex justify-center mt-4">
            <VPagination
                :model-value="page"
                :length="lastPage"
                :total-visible="7"
                @update:model-value="onPage" />
        </div>
    </VSheet>
</template>

<style scoped>

</style>
