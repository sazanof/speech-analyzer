<script>
import { convertSeconds } from '../../js/helpers/convertSeconds.js'

export default {
    name: 'RecordPlayer',
    data() {
        return {
            opened: false,
            volume: 0.5,
            mute: false,
            total: 0,
            stamp: 0,
            percents: 0,
            freeze: false,
            audio: new Audio(),
            invert: false
        }
    },
    computed: {
        activeRecord() {
            return this.$store.getters['getActiveRecord']
        },
        activeCall() {
            return this.$store.getters['getActiveCall']
        },
        playing() {
            return this.activeRecord.playing
        },
        url() {
            return this.activeRecord.url
        },
        invertTime() {
            return this.total - this.stamp
        },
        stampHMS() {
            const { h, m, s } = convertSeconds(this.stamp)
            return {
                h: h.toString().padStart(2, '0'),
                m: m.toString().padStart(2, '0'),
                s: s.toString().padStart(2, '0')
            }
        },
        invertHMS() {
            const { h, m, s } = convertSeconds(this.invertTime)
            return {
                h: h.toString().padStart(2, '0'),
                m: m.toString().padStart(2, '0'),
                s: s.toString().padStart(2, '0')
            }
        }
    },
    watch: {
        'activeRecord.url'(url, oldUrl) {
            if (url === oldUrl || !this.opened) {
                return
            }
            this.stamp = 0
            this.audio.currentTime = 0
            this.audio.src = url
            this.total = this.activeRecord.duration
            if (this.activeRecord.playing) {
                this.onPlay()
            }
        },
        'activeRecord.playing'(playing) {
            if (!this.opened) {
                if (playing) {
                    this.opened = true
                }
                return
            }
            if (playing) {
                if (this.audio.paused) {
                    this.audio.src = this.url
                    this.audio.volume = this.volume
                    this.audio.play()
                }
            } else {
                this.audio.pause()
            }
        },
        opened() {
            this.total = this.activeRecord.duration
            if (!this.opened) {
                this.onPause()
            } else {
                if (this.playing) {
                    this.$nextTick(() => {
                        this.stamp = 0
                        this.audio.currentTime = 0
                        this.audio.src = this.url
                        this.total = this.activeRecord.duration
                        this.onPlay()
                    })
                }
            }
        }
    },
    mounted() {
        this.audio.addEventListener('timeupdate', this.onTimeUpdate, true)
    },
    unmounted() {
        this.audio.removeEventListener('timeupdate', this.onTimeUpdate, true)
    },
    methods: {
        onPause() {
            this.$store.commit('setRecordPlayStatus', false)
            //
            this.audio.pause()
        },
        onPlay() {
            this.$store.commit('setRecordPlayStatus', true)

            this.audio.src = this.url
            this.audio.volume = this.volume
            this.audio.play()
        },
        playRecord(force = false) {
            if (force) {
                this.audio.currentTime = 0
            } else {
                if (!this.activeRecord.playing) {
                    this.onPlay()
                } else {
                    this.onPause()
                }
            }
        },
        onUpdateVolume(val) {
            if (val <= 1 && val >= 0.1) {
                this.volume = val
                this.audio.volume = this.volume
            }
        },
        onMute() {
            this.mute = !this.mute
            this.audio.muted = this.mute
        },
        onTimeUpdate() {
            this.stamp = Math.round(this.audio.currentTime)
            //const percents = Math.round(100 * this.stamp / this.total)
            // this.percents = percents > 100 ? 100 : percents
        },
        onUpdateCurrentTime(time) {
            this.audio.currentTime = time
            this.stamp = time
        },
        onFreeze(freeze) {
            this.freeze = freeze
            if (this.freeze) {
                this.onPause()
            } else {
                this.onPlay()
            }
        },
        convertSeconds
    }
}
</script>

<template>
    <VBottomSheet
        v-model="opened">
        <VCard rounded="0">
            <template #title>
                {{ $t('Call record #{id}', {id: activeCall?.id}) }}
            </template>
            <template #append>
                <VBtn
                    size="x-large"
                    prepend-icon="mdi-phone"
                    color="default"
                    :text="activeCall?.employee?.full_name" />
                <VBtn
                    size="x-large"
                    color="default"
                    variant="text"
                    readonly
                    :icon="activeCall?.direction === 'in' ? 'mdi-arrow-left' : 'mdi-arrow-right'" />
                <VBtn
                    prepend-icon="mdi-account"
                    size="x-large"
                    color="default"
                    :text="activeCall?.contact_phone_number" />
            </template>
            <template #text>
                <VCard
                    width="100%"
                    max-width="100%"
                    rounded="0"
                    elevation="0">
                    <template #prepend>
                        <VBtn
                            color="default"
                            variant="text"
                            density="comfortable"
                            rounded
                            icon="mdi-rewind"
                            @click="playRecord(true)" />
                        <VBtn
                            color="default"
                            variant="text"
                            density="comfortable"
                            rounded
                            :icon="activeRecord.playing ? 'mdi-pause' : 'mdi-play'"
                            @click="playRecord(false)" />
                    </template>
                    <template #title>
                        <div class="px-4 py-2">
                            <VSlider
                                v-model="stamp"
                                :min="0"
                                :max="total"
                                :step="1"
                                @update:model-value="onUpdateCurrentTime" />
                        </div>
                    </template>
                    <template #append>
                        <VBtn
                            variant="text"
                            color="default"
                            @click="invert = !invert">
                            <span v-if="invert">
                                {{ `${stampHMS.h}:${stampHMS.m}:${stampHMS.s}` }}
                            </span>
                            <span v-else>
                                {{ `${invertHMS.h}:${invertHMS.m}:${invertHMS.s}` }}
                            </span>
                        </VBtn>
                        <VSlider
                            v-model="volume"
                            track-size="2"
                            width="170"
                            :min="0.1"
                            :max="1"
                            :step="0.1"
                            @update:model-value="onUpdateVolume">
                            <template #prepend>
                                <VBtn
                                    color="default"
                                    variant="text"
                                    density="comfortable"
                                    rounded
                                    icon="mdi-volume-minus"
                                    @click="onUpdateVolume(volume - 0.1)" />
                            </template>
                            <template #append>
                                <VBtn
                                    color="default"
                                    variant="text"
                                    density="comfortable"
                                    rounded
                                    icon="mdi-volume-plus"
                                    @click="onUpdateVolume(volume + 0.1)" />
                            </template>
                        </VSlider>
                        <VBtn
                            color="default"
                            variant="text"
                            density="comfortable"
                            rounded
                            :icon="mute ? 'mdi-volume-mute' :'mdi-volume-high'"
                            @click="onMute" />
                        <VBtn
                            color="default"
                            variant="text"
                            density="comfortable"
                            rounded
                            icon="mdi-download"
                            :href="activeRecord.url"
                            target="_blank" />
                    </template>
                </VCard>
            </template>
        </VCard>
    </VBottomSheet>
</template>

<style scoped>

</style>
