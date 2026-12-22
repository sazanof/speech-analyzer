import js from '@eslint/js'
import pluginVue from 'eslint-plugin-vue'
import globals from 'globals'

// Правила перенесены из PHP-проекта (calls.it.mosgortur.loc/.eslintrc.json),
// но в формате flat config: ESLint 9+ больше не читает .eslintrc.
const styleRules = {
    semi: ['error', 'never'],
    quotes: ['error', 'single', { avoidEscape: true }],
    'no-unused-vars': ['error', { argsIgnorePattern: '^_' }],
    'comma-dangle': ['error', {
        arrays: 'never',
        objects: 'never',
        imports: 'never',
        exports: 'never',
        functions: 'never'
    }],
    indent: ['error', 4, { SwitchCase: 1 }],
    'object-curly-spacing': ['error', 'always'],
    'array-bracket-spacing': ['error', 'always'],
    'key-spacing': ['error', { beforeColon: false, afterColon: true }],
    'vue/html-indent': ['error', 4, {
        attribute: 1,
        baseIndent: 1,
        closeBracket: 0,
        alignAttributesVertically: true,
        ignores: []
    }],
    'vue/html-closing-bracket-spacing': ['error', {
        startTag: 'never',
        endTag: 'never',
        selfClosingTag: 'always'
    }],
    'vue/html-closing-bracket-newline': ['error', {
        singleline: 'never',
        multiline: 'never'
    }],
    'vue/multi-word-component-names': 'off',
    // Плотная разметка: несколько атрибутов в строке и контент в одну строку.
    'vue/max-attributes-per-line': 'off',
    'vue/singleline-html-element-content-newline': 'off',
    // Подсветка реплик приходит с бэкенда уже экранированной.
    'vue/no-v-html': 'off',
    'vue/no-side-effects-in-computed-properties': 'warn',
    'vue/order-in-components': ['error', {
        order: [
            'el',
            'name',
            'key',
            'parent',
            'functional',
            ['delimiters', 'comments'],
            ['components', 'directives', 'filters'],
            'extends',
            'mixins',
            ['provide', 'inject'],
            'ROUTER_GUARDS',
            'layout',
            'middleware',
            'validate',
            'scrollToTop',
            'transition',
            'loading',
            'inheritAttrs',
            'model',
            ['props', 'propsData'],
            'emits',
            'setup',
            'asyncData',
            'data',
            'fetch',
            'head',
            'computed',
            'watch',
            'watchQuery',
            'LIFECYCLE_HOOKS',
            'methods',
            ['template', 'render'],
            'renderError'
        ]
    }]
}

export default [
    {
        ignores: ['node_modules/**', 'dist/**', '.vite/**']
    },
    js.configs.recommended,
    ...pluginVue.configs['flat/recommended'],
    {
        files: ['**/*.{js,vue}'],
        languageOptions: {
            ecmaVersion: 2022,
            sourceType: 'module',
            globals: {
                ...globals.browser
            }
        },
        rules: styleRules
    },
    {
        // Конфиг и служебные файлы выполняются в Node.
        files: ['*.config.js'],
        languageOptions: {
            globals: {
                ...globals.node
            }
        }
    }
]
