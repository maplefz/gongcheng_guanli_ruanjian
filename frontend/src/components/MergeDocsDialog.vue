<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { MessagePlugin } from 'tdesign-vue-next';

import { mergeDocs } from '../api/tools';
import { icons } from './icons';

/**
 * 「合并文档」对话框：多选 docx → 用列表排出顺序 → 合并成一个文件下载。
 *
 * 排序有两种方式（都支持）：
 * 1. 点击行选中，再点行尾「上移 / 下移」；
 * 2. 在文档名上按住约 0.2 秒后拖动到目标位置（鼠标 / 触屏通用，长按才开始拖，避免误触）。
 *
 * 顺序即合并顺序，后端按 FormData 顺序合并，并在每份后续文档开头插入分页符。
 */
const props = defineProps<{ visible: boolean }>();
const emit = defineEmits<{ (e: 'update:visible', value: boolean): void }>();

const UploadIcon = icons.upload;
const ArrowUpIcon = icons.arrowUp;
const ArrowDownIcon = icons.arrowDown;
const CloseIcon = icons.close;

const files = ref<File[]>([]);
const selectedIndex = ref(-1);
const merging = ref(false);
const inputRef = ref<HTMLInputElement | null>(null);

/** 拖动状态：-1 表示没有拖动；overIndex 是当前悬停到的目标行 */
const draggingIndex = ref(-1);
const overIndex = ref(-1);
const isDragging = computed(() => draggingIndex.value >= 0);

const visibleModel = computed({
  get: () => props.visible,
  set: (value: boolean) => emit('update:visible', value),
});

const close = () => {
  if (merging.value) return;
  visibleModel.value = false;
};

const resetAll = () => {
  files.value = [];
  selectedIndex.value = -1;
  draggingIndex.value = -1;
  overIndex.value = -1;
};

const clearAll = () => {
  resetAll();
  if (inputRef.value) inputRef.value.value = '';
};

// ---------- 选择文件 ----------
const handleFilesChange = (event: Event) => {
  const input = event.target as HTMLInputElement;
  const picked = Array.from(input.files ?? []);
  // 允许改选：input 清空，下一次选同名文件也能触发 change
  input.value = '';
  if (picked.length === 0) return;

  const accepted: File[] = [];
  const rejected: string[] = [];
  picked.forEach((file) => {
    // 只认 .docx（.doc 是老二进制格式，python-docx / docxcompose 打不开）
    if (/\.docx$/i.test(file.name)) accepted.push(file);
    else rejected.push(file.name);
  });

  if (accepted.length > 0) {
    files.value = [...files.value, ...accepted];
    selectedIndex.value = files.value.length - 1;
  }
  if (rejected.length > 0) {
    MessagePlugin.warning(`已跳过 ${rejected.length} 个非 .docx 文件：${rejected.join('、')}`);
  }
};

// ---------- 排序 ----------
const moveRow = (from: number, to: number) => {
  if (to < 0 || to >= files.value.length || from === to) return;
  const next = [...files.value];
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item);
  files.value = next;
  selectedIndex.value = to;
};

const removeRow = (index: number) => {
  files.value = files.value.filter((_, i) => i !== index);
  selectedIndex.value = Math.min(selectedIndex.value, files.value.length - 1);
};

const formatSize = (size: number) => {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
};

// ---------- 长按拖动 ----------
const LONG_PRESS_MS = 200;
const MOVE_TOLERANCE = 8; // 长按前移动超过这个距离视为滚动/选择，不再进入拖动
let pressTimer: number | null = null;
let pressStart = { x: 0, y: 0 };

const clearPressTimer = () => {
  if (pressTimer !== null) {
    window.clearTimeout(pressTimer);
    pressTimer = null;
  }
};

const rowIndexAt = (x: number, y: number) => {
  const element = document.elementFromPoint(x, y)?.closest('[data-row-index]');
  if (!element) return -1;
  const index = Number((element as HTMLElement).dataset.rowIndex);
  return Number.isInteger(index) ? index : -1;
};

const handlePointerDown = (event: PointerEvent, index: number) => {
  if (event.pointerType === 'mouse' && event.button !== 0) return;
  selectedIndex.value = index;
  pressStart = { x: event.clientX, y: event.clientY };
  clearPressTimer();
  pressTimer = window.setTimeout(() => {
    pressTimer = null;
    draggingIndex.value = index;
    overIndex.value = index;
  }, LONG_PRESS_MS);
};

const handlePointerMove = (event: PointerEvent) => {
  if (!isDragging.value) {
    // 长按计时中用户已经移开：当作滚动 / 点击，取消长按
    const dx = Math.abs(event.clientX - pressStart.x);
    const dy = Math.abs(event.clientY - pressStart.y);
    if (dx > MOVE_TOLERANCE || dy > MOVE_TOLERANCE) clearPressTimer();
    return;
  }
  event.preventDefault();
  const target = rowIndexAt(event.clientX, event.clientY);
  if (target >= 0) overIndex.value = target;
};

const handlePointerUp = () => {
  clearPressTimer();
  if (isDragging.value) {
    moveRow(draggingIndex.value, overIndex.value);
    draggingIndex.value = -1;
    overIndex.value = -1;
  }
};

onMounted(() => {
  window.addEventListener('pointermove', handlePointerMove, { passive: false });
  window.addEventListener('pointerup', handlePointerUp);
  window.addEventListener('pointercancel', handlePointerUp);
});

onBeforeUnmount(() => {
  clearPressTimer();
  window.removeEventListener('pointermove', handlePointerMove);
  window.removeEventListener('pointerup', handlePointerUp);
  window.removeEventListener('pointercancel', handlePointerUp);
});

// ---------- 合并 ----------
const handleMerge = async () => {
  if (files.value.length === 0) {
    MessagePlugin.warning('请先选择要合并的文档');
    return;
  }
  merging.value = true;
  try {
    await mergeDocs(files.value);
    MessagePlugin.success('合并成功');
    resetAll();
    visibleModel.value = false;
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  } finally {
    merging.value = false;
  }
};
</script>

<template>
  <t-dialog
    v-model:visible="visibleModel"
    header="合并文档"
    :width="680"
    :footer="false"
    :close-on-overlay-click="false"
    @close="close"
  >
    <div class="merge-docs">
      <div class="merge-docs__toolbar">
        <t-button variant="outline" @click="inputRef?.click()">
          <template #icon><UploadIcon /></template>
          选择文档
        </t-button>
        <t-button variant="text" :disabled="!files.length" @click="clearAll">清空</t-button>
        <span class="merge-docs__hint">可多选 .docx；列表顺序即合并顺序</span>
      </div>
      <input
        ref="inputRef"
        type="file"
        accept=".docx"
        multiple
        hidden
        @change="handleFilesChange"
      />

      <div class="merge-docs__list">
        <div
          v-for="(file, index) in files"
          :key="`${file.name}-${index}`"
          :data-row-index="index"
          class="merge-docs__row"
          :class="{
            'is-selected': selectedIndex === index,
            'is-dragging': draggingIndex === index,
            'is-over': isDragging && overIndex === index && draggingIndex !== index,
          }"
          @pointerdown="handlePointerDown($event, index)"
        >
          <span class="merge-docs__index">{{ index + 1 }}</span>
          <span class="merge-docs__name" :title="file.name">{{ file.name }}</span>
          <span class="merge-docs__size">{{ formatSize(file.size) }}</span>
          <t-button
            variant="text"
            shape="square"
            size="small"
            :disabled="index === 0"
            title="上移"
            @pointerdown.stop
            @click.stop="moveRow(index, index - 1)"
          >
            <template #icon><ArrowUpIcon /></template>
          </t-button>
          <t-button
            variant="text"
            shape="square"
            size="small"
            :disabled="index === files.length - 1"
            title="下移"
            @pointerdown.stop
            @click.stop="moveRow(index, index + 1)"
          >
            <template #icon><ArrowDownIcon /></template>
          </t-button>
          <t-button
            variant="text"
            shape="square"
            size="small"
            title="移除"
            @pointerdown.stop
            @click.stop="removeRow(index)"
          >
            <template #icon><CloseIcon /></template>
          </t-button>
        </div>

        <div v-if="!files.length" class="merge-docs__empty">
          还没有选择文档，点击「选择文档」可一次选多个 .docx
        </div>
      </div>

      <div class="merge-docs__tips">
        排序：点击文档名选中后按「上移 / 下移」，或按住文档名约 0.2 秒拖动到目标位置。
        合并时每份文档自动另起一页。
      </div>

      <div class="merge-docs__footer">
        <span class="merge-docs__count">共 {{ files.length }} 个文档</span>
        <t-space>
          <t-button variant="outline" :disabled="merging" @click="close">取消</t-button>
          <t-button theme="primary" :loading="merging" @click="handleMerge">合并</t-button>
        </t-space>
      </div>
    </div>
  </t-dialog>
</template>

<style scoped>
/* 「合并文档」对话框私有样式（原 styles/index.css） */
.merge-docs__toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
}

.merge-docs__hint {
  margin-left: auto;
  font-size: 12px;
  color: var(--td-text-color-placeholder, rgba(0, 0, 0, 0.4));
}

.merge-docs__list {
  min-height: 120px;
  max-height: 320px;
  margin-top: 10px;
  padding: 4px;
  overflow-y: auto;
  border: 1px solid var(--td-border-level-1-color, #e7e7e7);
  border-radius: 6px;
}

.merge-docs__row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 8px;
  border-radius: 4px;
  cursor: pointer;
  /* 长按拖动时不要选中文字 */
  user-select: none;
}

.merge-docs__row:hover {
  background: var(--td-bg-color-container-hover, #f3f3f3);
}

.merge-docs__row.is-selected {
  background: var(--td-brand-color-light, #ecf2fe);
}

.merge-docs__row.is-dragging {
  opacity: 0.45;
}

/* 拖动时用顶部蓝线标出「松手后插到这里」 */
.merge-docs__row.is-over {
  box-shadow: inset 0 2px 0 0 var(--td-brand-color, #0052d9);
}

.merge-docs__index {
  width: 20px;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  color: var(--td-text-color-placeholder, rgba(0, 0, 0, 0.4));
}

.merge-docs__name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.merge-docs__size {
  font-size: 12px;
  color: var(--td-text-color-placeholder, rgba(0, 0, 0, 0.4));
}

.merge-docs__empty {
  padding: 40px 0;
  font-size: 13px;
  text-align: center;
  color: var(--td-text-color-placeholder, rgba(0, 0, 0, 0.4));
}

.merge-docs__tips {
  margin-top: 8px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--td-text-color-placeholder, rgba(0, 0, 0, 0.4));
}

.merge-docs__footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 12px;
}

.merge-docs__count {
  font-size: 12px;
  color: var(--td-text-color-secondary, rgba(0, 0, 0, 0.6));
}
</style>
