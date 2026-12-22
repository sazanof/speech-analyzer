import '@mdi/font/css/materialdesignicons.css'
import 'vuetify/styles'
import { createVuetify } from 'vuetify'
import { aliases, mdi } from 'vuetify/iconsets/mdi'
import * as components from 'vuetify/components'
import * as directives from 'vuetify/directives'
import router from './router/router'
import store from './store/store'
import { setupI18n, loadLocaleMessages, plural } from './i18n'

import App from '../components/App.vue'
import { createApp } from 'vue'
import { ru } from 'vuetify/locale'


const vuetify = createVuetify({
    components,
    directives,
    locale: {
        locale: 'ru',
        fallback: 'en',
        messages: { ru }
    },
    icons: {
        defaultSet: 'mdi',
        aliases,
        sets: {
            mdi
        }
    },
    defaults: {
        global: {
            rounded: 'md',
            hideDetails: true
        },
        VChip: {
            rounded: 'pill'
        },
        VAppBar: {
            rounded: 0,
            border: 'b-md',
            elevation: 0,
            VBtn: {
                color: 'default',
                variant: 'plain',
                rounded: 'lg'
            },
            VAppBarNavIcon: {
                VBtn: {
                    variant: 'plain',
                    rounded: 'lg'
                }
            }
        },
        VTextField: {
            density: 'compact',
            variant: 'outlined',
            hideDetails: true
        },
        VCheckbox: {
            density: 'compact',
            variant: 'outlined',
            hideDetails: true
        },
        VAutocomplete: {
            density: 'compact',
            variant: 'outlined',
            hideDetails: true
        },
        VProgressLinear: {
            rounded: true,
            height: 10,
            color: 'primary'
        },
        VTextarea: {
            density: 'compact',
            variant: 'outlined',
            hideDetails: true
        },
        VFileInput: {
            density: 'compact',
            variant: 'outlined',
            hideDetails: true
        },
        VDialog: {
            VCard: {
                rounded: 'lg'
            }
        },
        VSelect: {
            density: 'compact',
            variant: 'outlined',
            hideDetails: true
        },
        VBtn: {
            variant: 'flat',
            color: 'yellow-darken-2'
        },
        VNavigationDrawer: {
            VListItem: {
                class: 'pa-2 mt-2'
            }
        },
        VBtnToggle: {
            VBtn: {
                rounded: 'default'
            }
        },
        VSwitch: {
            color: 'yellow-darken-2'
        },
        VDatePicker: {
            firstDayOfWeek: 1,
            VBtn: {
                color: 'default'
            }
        },
        VTable: {
            hover: true,
            density: 'compact'
        },
        VText: {
            density: 'compact',
            variant: 'outlined',
            hideDetails: true
        }
    }
})


const i18n = setupI18n({
    legacy: false, // you must set `false`, to use Composition API
    locale: 'ru',
    pluralizationRules: {
        ru: plural
    }
})
loadLocaleMessages(i18n, i18n.global.locale).then(() => {
    const app = createApp(App)
    app.use(store)
    app.use(i18n)
    app.use(router)
    app.use(vuetify)
    app.mount('#app')
})
