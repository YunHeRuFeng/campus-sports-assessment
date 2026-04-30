<script setup lang="ts">
import { Camera, Info, PlayCircle, UploadCloud } from "lucide-vue-next";
import { computed, ref } from "vue";
import type { CameraView, UploadVideoPayload } from "../types/api";

const props = defineProps<{
  disabled?: boolean;
  uploading?: boolean;
}>();

const emit = defineEmits<{
  submit: [payload: UploadVideoPayload & { title: string }];
}>();

const file = ref<File | null>(null);
const title = ref("第 5 周立定跳远训练");
const cameraView = ref<CameraView>("side");
const notes = ref("侧前方固定机位，学生单人完成立定跳远。");

const selectedFileLabel = computed(() => {
  if (!file.value) {
    return "选择 mp4 视频文件";
  }
  const sizeMb = file.value.size / 1024 / 1024;
  return `${file.value.name} · ${sizeMb.toFixed(1)} MB`;
});

function handleFileChange(event: Event): void {
  const input = event.target as HTMLInputElement;
  file.value = input.files?.[0] ?? null;
}

function submitUpload(): void {
  if (!file.value) {
    return;
  }

  emit("submit", {
    file: file.value,
    camera_view: cameraView.value,
    notes: notes.value,
    title: title.value
  });
}
</script>

<template>
  <section class="panel upload-card">
    <div class="panel-heading">
      <div>
        <h2>视频上传</h2>
        <p>上传单人动作视频后创建姿态分析任务</p>
      </div>
    </div>

    <label class="field">
      <span><PlayCircle :size="15" aria-hidden="true" /> 评估标题</span>
      <input v-model="title" type="text" :disabled="props.disabled || props.uploading" />
    </label>

    <label class="upload-drop" :class="{ disabled: props.disabled || props.uploading }">
      <UploadCloud :size="28" aria-hidden="true" />
      <strong>{{ selectedFileLabel }}</strong>
      <span>建议固定机位、画面包含完整身体和起落区域</span>
      <input type="file" accept="video/mp4,video/webm,video/quicktime" :disabled="props.disabled || props.uploading" @change="handleFileChange" />
    </label>

    <div class="field-grid two">
      <label class="field">
        <span><Camera :size="15" aria-hidden="true" /> 拍摄角度</span>
        <select v-model="cameraView" :disabled="props.disabled || props.uploading">
          <option value="side">侧面</option>
          <option value="front_side">侧前方</option>
          <option value="unknown">未知</option>
        </select>
      </label>
      <label class="field">
        <span><Info :size="15" aria-hidden="true" /> 拍摄备注</span>
        <input v-model="notes" type="text" :disabled="props.disabled || props.uploading" />
      </label>
    </div>

    <div class="capture-checklist">
      <span>拍摄规范检查</span>
      <ul>
        <li>单名学生入镜，避免多人遮挡</li>
        <li>脚踝、膝、髋、肩全程可见</li>
        <li>建议横屏 720p 以上，30fps</li>
      </ul>
    </div>

    <button class="primary-button" type="button" :disabled="!file || props.disabled || props.uploading" @click="submitUpload">
      <UploadCloud :size="16" aria-hidden="true" />
      {{ props.uploading ? "正在创建任务" : "创建分析任务" }}
    </button>
  </section>
</template>
