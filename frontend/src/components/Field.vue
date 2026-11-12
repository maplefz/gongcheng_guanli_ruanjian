<template>
  <div :class="inline ? 'field field--inline' : 'field'">
    <span class="field__label">
      {{ label }}
      <t-tooltip
        v-if="hint"
        placement="bottom"
        theme="light"
        :show-arrow="false"
        :content="hint"
        :overlay-style="{ maxWidth: '280px' }"
      >
        <component :is="InfoCircleIcon" class="field__hint-icon" />
      </t-tooltip>
    </span>
    <div
      class="field__control"
      :class="{ 'field__control--fluid': controlWidth === '100%' }"
      :style="controlWidth ? { width: controlWidth } : undefined"
    >
      <slot />
    </div>
  </div>
</template>

<script setup lang="ts">
import { icons } from './icons';

/**
 * 统一的「标签 + 控件」字段（TDesign 的 DatePicker/Textarea 无 label 属性）。
 * hint 存在时在标签右侧渲染 info-circle 图标，悬浮显示填写提示。
 *
 * 默认竖排（标签在上、控件在下）；inline 时横排（标签在左、控件在右），
 * 配合 controlWidth 控制输入框宽度（工序资料窗口：数字/日期 180px，文本占满整行）。
 */
withDefaults(
  defineProps<{ label: string; hint?: string; inline?: boolean; controlWidth?: string }>(),
  { inline: false, controlWidth: '' },
);

const InfoCircleIcon = icons.infoCircle;
</script>

<style scoped>
.field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.field--inline {
  flex-direction: row;
  align-items: center;
  gap: 10px;
}

.field--inline .field__label {
  flex: none;
}

.field__control {
  flex: none;
}

/* 占满整行时不能再用 width:100% + flex:none（会撑出容器），改成可伸缩 */
.field__control--fluid {
  flex: 1 1 auto;
  min-width: 0;
}

.field__control :deep(.t-input),
.field__control :deep(.t-input-number),
.field__control :deep(.t-select),
.field__control :deep(.t-date-picker) {
  width: 100%;
}
</style>
