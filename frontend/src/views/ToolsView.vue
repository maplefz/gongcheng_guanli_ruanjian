<script setup lang="ts">
import { ref } from 'vue';

import MergeDocsDialog from '../components/MergeDocsDialog.vue';
import { icons } from '../components/icons';

/**
 * 小工具页：与具体层级无关的独立工具入口。
 *
 * 当前只有「合并文档」：多选 docx → 调整顺序 → 合并成一个 Word（每份另起一页）。
 * 工具不依赖项目数据，切项目不影响正在打开的工具。
 * 顶栏与侧栏由 PageLayout 统一提供。
 */
const File1Icon = icons.file1;

const mergeVisible = ref(false);
</script>

<template>
  <section class="tools-page">
    <h3 class="section-title">文档工具</h3>
    <div class="tools-card">
      <div class="tools-card__body">
        <div class="tools-card__title">
          <File1Icon />
          合并文档
        </div>
        <p class="tools-card__desc">
          把多份 .docx 按你排好的顺序合并成一个 Word，每份文档自动另起一页。
        </p>
      </div>
      <t-button theme="primary" @click="mergeVisible = true">合并文档</t-button>
    </div>
  </section>

  <MergeDocsDialog v-model:visible="mergeVisible" />
</template>

<style scoped>
/* 小工具页私有样式（原 styles/index.css） */
.tools-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-width: 820px;
}

.tools-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 16px;
  border: 1px solid var(--td-border-level-1-color, #e7e7e7);
  border-radius: 6px;
}

.tools-card__title {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 4px;
  font-size: 14px;
  font-weight: 600;
}

.tools-card__desc {
  margin: 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--td-text-color-secondary, rgba(0, 0, 0, 0.6));
}
</style>
