<script setup lang="ts">
import type { Component } from "vue";
import {
  BarChart3,
  BookOpen,
  ClipboardCheck,
  FileText,
  GraduationCap,
  LayoutDashboard,
  Settings,
  Users
} from "lucide-vue-next";

defineProps<{
  activeView: string;
}>();

const emit = defineEmits<{
  "update:activeView": [value: string];
}>();

const navItems: Array<{ key: string; label: string; caption: string; icon: Component }> = [
  { key: "workspace", label: "工作台", caption: "班级统计与待办", icon: LayoutDashboard },
  { key: "assessment", label: "动作评估", caption: "选择学生并上传", icon: ClipboardCheck },
  { key: "report", label: "分析报告", caption: "2D 骨架与评分", icon: BarChart3 },
  { key: "classes", label: "班级管理", caption: "班级与学生概览", icon: Users },
  { key: "students", label: "学生档案", caption: "历史记录与趋势", icon: GraduationCap },
  { key: "rules", label: "规则说明", caption: "评分细则口径", icon: BookOpen }
];
</script>

<template>
  <aside class="sidebar">
    <div class="brand-block">
      <div class="brand-mark">体</div>
      <div>
        <strong>校园体育评估</strong>
        <span>教师后台</span>
      </div>
    </div>

    <nav class="sidebar-nav" aria-label="教师后台导航">
      <button
        v-for="item in navItems"
        :key="item.key"
        class="nav-item"
        :class="{ active: activeView === item.key }"
        type="button"
        @click="emit('update:activeView', item.key)"
      >
        <component :is="item.icon" :size="18" aria-hidden="true" />
        <span>
          <strong>{{ item.label }}</strong>
          <small>{{ item.caption }}</small>
        </span>
      </button>
    </nav>

    <div class="sidebar-footer">
      <Settings :size="16" aria-hidden="true" />
      <span>单目视频 · 2D 姿态骨架</span>
    </div>
  </aside>
</template>
