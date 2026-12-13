<script>
export default {
    name: 'LogoItem',
    props: {
        size: {
            type: Number,
            default: 100
        },
        fill: {
            type: String,
            default: 'white'
        }
    }
}
</script>

<template>
    <svg
        xmlns="http://www.w3.org/2000/svg"
        xml:space="preserve"
        :width="`${size}px`"
        :height="`${size}px`"
        version="1.1"
        shape-rendering="geometricPrecision"
        text-rendering="geometricPrecision"
        image-rendering="optimizeQuality"
        fill-rule="evenodd"
        clip-rule="evenodd"
        :viewBox="`0 0 240 240`"
        xmlns:xlink="http://www.w3.org/1999/xlink">
        <g :fill="`${fill}`">
            <g id="_2412172155584">
                <polygon

                    points="209.73,113.84 242.33,113.84 242.33,136.64 209.73,136.64 " />
                <polygon

                    points="177.05,54.49 200.1,31.44 216.22,47.58 193.18,70.63 " />
                <polygon

                    points="52.64,68.31 29.59,45.28 45.72,29.16 68.76,52.2 " />
                <polygon

                    points="33.78,136.64 1.18,136.64 1.18,113.84 33.78,113.84 " />
                <polygon

                    points="68.76,195.04 45.72,218.08 29.59,201.96 52.64,178.91 " />
                <polygon

                    points="134.78,244.19 111.98,244.19 111.98,211.6 134.78,211.6 " />
                <polygon

                    points="111.99,3.05 134.79,3.05 134.79,35.64 111.99,35.64 " />
                <path

                    d="M186.92 123.62c0,35.99 -29.17,65.17 -65.18,65.17 -35.97,0 -65.17,-29.18 -65.17,-65.17 0,-35.99 29.2,-65.17 65.17,-65.17 36.01,0 65.18,29.18 65.18,65.17zm-65.18 -39.1c-21.59,0 -39.09,17.49 -39.09,39.1 0,21.59 17.5,39.1 39.09,39.1 21.59,0 39.12,-17.51 39.12,-39.1 0,-21.61 -17.53,-39.1 -39.12,-39.1z" />
                <polygon

                    points="193.18,176.61 216.22,199.66 200.1,215.78 177.05,192.74 " />
            </g>
        </g>
    </svg>
</template>

<style scoped>

</style>
