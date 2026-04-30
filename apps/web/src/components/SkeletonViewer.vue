<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type { KeypointPayload, Landmark } from "../types/api";

const props = defineProps<{
  keypoints?: KeypointPayload | null;
  activeFrame?: number | null;
  activePhaseName?: string;
  highlightedMetricCode?: string;
  videoPreviewUrl?: string;
}>();

const videoElement = ref<HTMLVideoElement | null>(null);
const playbackFrame = ref<number | null>(null);

const landmarkLabels: Record<string, string> = {
  nose: "鼻尖",
  left_shoulder: "左肩",
  right_shoulder: "右肩",
  left_elbow: "左肘",
  right_elbow: "右肘",
  left_wrist: "左腕",
  right_wrist: "右腕",
  left_hip: "左髋",
  right_hip: "右髋",
  left_knee: "左膝",
  right_knee: "右膝",
  left_ankle: "左踝",
  right_ankle: "右踝"
};

const boneDefinitions = [
  ["left_shoulder", "right_shoulder", "trunk"],
  ["left_hip", "right_hip", "trunk"],
  ["left_shoulder", "left_hip", "trunk"],
  ["right_shoulder", "right_hip", "trunk"],
  ["left_shoulder", "left_elbow", "left"],
  ["left_elbow", "left_wrist", "left"],
  ["right_shoulder", "right_elbow", "right"],
  ["right_elbow", "right_wrist", "right"],
  ["left_hip", "left_knee", "left"],
  ["left_knee", "left_ankle", "left"],
  ["right_hip", "right_knee", "right"],
  ["right_knee", "right_ankle", "right"]
] as const;

const currentFrame = computed(() => {
  const frames = props.keypoints?.frames ?? [];
  if (!frames.length) {
    return null;
  }
  const targetFrame = playbackFrame.value ?? props.activeFrame;
  if (targetFrame == null) {
    return frames[0];
  }
  return frames.reduce((nearest, frame) => {
    return Math.abs(frame.frame - targetFrame) < Math.abs(nearest.frame - targetFrame) ? frame : nearest;
  }, frames[0]);
});

const frameWidth = computed(() => Number(props.keypoints?.width) || 100);
const frameHeight = computed(() => Number(props.keypoints?.height) || 100);
const frameRate = computed(() => Number(props.keypoints?.fps) || 30);
const overlayViewBox = computed(() => `0 0 ${frameWidth.value} ${frameHeight.value}`);
const jointRadius = computed(() => Math.max(5, Math.min(frameWidth.value, frameHeight.value) * 0.012));

const landmarkMap = computed(() => {
  const map = new Map<string, Landmark>();
  currentFrame.value?.landmarks.forEach((landmark) => map.set(landmark.name, landmark));
  return map;
});

const riskLandmarks = computed(() => {
  const code = props.highlightedMetricCode ?? "";
  if (code.includes("knee")) {
    return new Set(["left_knee", "right_knee"]);
  }
  if (code.includes("hip")) {
    return new Set(["left_hip", "right_hip"]);
  }
  if (code.includes("arm")) {
    return new Set(["left_elbow", "right_elbow", "left_wrist", "right_wrist"]);
  }
  if (code.includes("trunk")) {
    return new Set(["left_shoulder", "right_shoulder", "left_hip", "right_hip"]);
  }
  return new Set<string>();
});

function pointX(landmark: Landmark): number {
  return landmark.pixel?.x ?? landmark.x * frameWidth.value;
}

function pointY(landmark: Landmark): number {
  return landmark.pixel?.y ?? landmark.y * frameHeight.value;
}

const segments = computed(() =>
  boneDefinitions
    .map(([startName, endName, side]) => {
      const start = landmarkMap.value.get(startName);
      const end = landmarkMap.value.get(endName);
      if (!start || !end) {
        return null;
      }
      return {
        key: `${startName}-${endName}`,
        side,
        x1: pointX(start),
        y1: pointY(start),
        x2: pointX(end),
        y2: pointY(end),
        risk: riskLandmarks.value.has(startName) || riskLandmarks.value.has(endName)
      };
    })
    .filter(Boolean)
);

const points = computed(() =>
  (currentFrame.value?.landmarks ?? []).map((landmark) => ({
    ...landmark,
    cx: pointX(landmark),
    cy: pointY(landmark),
    radius: riskLandmarks.value.has(landmark.name) ? jointRadius.value * 1.35 : jointRadius.value,
    label: landmarkLabels[landmark.name] ?? landmark.name,
    risk: riskLandmarks.value.has(landmark.name)
  }))
);

function syncPlaybackFrame(): void {
  const video = videoElement.value;
  if (!video || !Number.isFinite(video.currentTime)) {
    return;
  }
  playbackFrame.value = Math.round(video.currentTime * frameRate.value);
}

function seekToFrame(frame: number | null | undefined): void {
  const video = videoElement.value;
  if (!video || frame == null || !Number.isFinite(frame) || frameRate.value <= 0) {
    return;
  }
  const nextTime = frame / frameRate.value;
  if (Number.isFinite(nextTime) && Math.abs(video.currentTime - nextTime) > 0.08) {
    video.currentTime = nextTime;
  }
  playbackFrame.value = frame;
}

function handleVideoReady(): void {
  seekToFrame(props.activeFrame);
}

watch(
  () => props.activeFrame,
  (frame) => {
    if (props.videoPreviewUrl) {
      seekToFrame(frame);
    } else {
      playbackFrame.value = null;
    }
  }
);

watch(
  () => props.videoPreviewUrl,
  () => {
    playbackFrame.value = null;
  }
);
</script>

<template>
  <section class="skeleton-viewer">
    <div class="viewer-toolbar">
      <span>2D 视频骨架分析区</span>
      <strong>{{ activePhaseName ?? "示例帧" }}</strong>
    </div>

    <div class="video-plane">
      <video
        v-if="props.videoPreviewUrl"
        ref="videoElement"
        class="source-video"
        :src="props.videoPreviewUrl"
        controls
        muted
        playsinline
        @loadedmetadata="handleVideoReady"
        @timeupdate="syncPlaybackFrame"
        @seeked="syncPlaybackFrame"
        @pause="syncPlaybackFrame"
        @play="syncPlaybackFrame"
      />
      <div v-else class="video-placeholder">
        <span>原视频画面</span>
        <strong>单目视频 · 2D Pose Overlay</strong>
      </div>

      <svg class="skeleton-overlay" :viewBox="overlayViewBox" preserveAspectRatio="xMidYMid meet" aria-label="2D 姿态骨架">
        <line
          v-for="segment in segments"
          :key="segment?.key"
          :x1="segment?.x1"
          :y1="segment?.y1"
          :x2="segment?.x2"
          :y2="segment?.y2"
          class="bone-line"
          :class="[segment?.side, { risk: segment?.risk }]"
        />
        <circle
          v-for="point in points"
          :key="point.name"
          :cx="point.cx"
          :cy="point.cy"
          :r="point.radius"
          class="joint-point"
          :class="{ risk: point.risk }"
        >
          <title>{{ point.label }} · 可见度 {{ Math.round(point.visibility * 100) }}%</title>
        </circle>
      </svg>

      <div class="frame-readout">
        <span>Frame {{ currentFrame?.frame ?? "--" }}</span>
        <span>{{ currentFrame ? (currentFrame.time_ms / 1000).toFixed(2) : "--" }}s</span>
      </div>
    </div>
  </section>
</template>
