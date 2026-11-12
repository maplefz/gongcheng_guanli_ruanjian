<template>
  <t-date-picker
    style="width: 100%"
    format="YYYY-MM-DD"
    value-type="YYYY-MM-DD"
    clearable
    :placeholder="placeholder"
    :value="value ?? undefined"
    @change="handleChange"
  >
    <!--
      传入 marks 时接管日期单元格：TDesign 的 cell 插槽会替换掉默认的日期数字，
      所以这里必须自己把「日」渲染出来，再在已记录日期下方补一个小蓝点。
      插槽内容由本组件编译，属于本组件作用域，scoped 样式仍然生效。
    -->
    <template v-if="marks" #cell="{ value: cellValue }">
      <span class="date-cell">
        <span>{{ dayOf(cellValue) }}</span>
        <i v-if="hasMark(cellValue)" class="date-cell__dot" style="background: #0052d9" />
      </span>
    </template>
  </t-date-picker>
</template>

<script setup lang="ts">
/**
 * 日期输入统一封装：
 * - 对外只使用 YYYY-MM-DD 字符串，避免 TDesign 在初始值为空时回传 Date 对象，
 *   导致提交给后端时被序列化成带时区的 ISO 字符串；
 * - 可选 marks：已在其它业务里「有记录」的日期，日期面板里打小蓝点。
 */
import { computed } from 'vue';

const props = defineProps<{
  value: string | null;
  placeholder?: string;
  /** 需要打点的日期（YYYY-MM-DD）；不传则完全用默认单元格渲染 */
  marks?: string[];
}>();
const emit = defineEmits<{ change: [value: string | null] }>();

const pad = (n: number) => String(n).padStart(2, '0');
const keyOfDate = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

/** 单元格 value 可能是 Date、Dayjs 或字符串，统一取 YYYY-MM-DD。 */
function dateKeyOf(raw: unknown): string | null {
  if (!raw) return null;
  if (raw instanceof Date) return keyOfDate(raw);
  const obj = raw as {
    format?: (pattern: string) => string;
    date?: () => number;
    $y?: number;
    $M?: number;
    $D?: number;
  };
  if (typeof obj.format === 'function') return obj.format('YYYY-MM-DD');
  if (obj.$y !== undefined && obj.$M !== undefined && obj.$D !== undefined) {
    return `${obj.$y}-${pad(obj.$M + 1)}-${pad(obj.$D)}`;
  }
  if (typeof raw === 'string') return raw.slice(0, 10);
  return null;
}

/** 自己渲染单元格里的「日」数字。 */
function dayOf(raw: unknown): string | number {
  if (raw instanceof Date) return raw.getDate();
  const obj = raw as { date?: () => number; $D?: number };
  if (typeof obj.date === 'function') return obj.date();
  if (obj.$D !== undefined) return obj.$D;
  if (typeof raw === 'string') return Number(raw.split('-')[2]) || '';
  return '';
}

const marksSet = computed(() => new Set(props.marks ?? []));
const hasMark = (raw: unknown) => {
  const key = dateKeyOf(raw);
  return key !== null && marksSet.value.has(key);
};

/** 把 TDesign 可能返回的 Date 对象/字符串统一归一化为 YYYY-MM-DD。 */
function normalize(raw: unknown): string | null {
  if (!raw) return null;
  if (raw instanceof Date) return keyOfDate(raw);
  if (typeof raw === 'string') return raw || null;
  return null;
}

const handleChange = (raw: unknown) => emit('change', normalize(raw));
</script>

<style scoped>
.date-cell {
  position: relative;
  display: inline-flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  min-height: 24px;
  line-height: 1.2;
}

.date-cell__dot {
  display: block;
  width: 4px;
  height: 4px;
  margin-top: 2px;
  border-radius: 50%;
}
</style>
