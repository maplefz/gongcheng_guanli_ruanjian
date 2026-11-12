<template>
  <t-table
    row-key="id"
    size="small"
    hover
    bordered
    :loading="loading"
    empty="暂无工序，请在下方添加"
    :data="processes"
    :columns="columns"
    :row-class-name="rowClassName"
    @row-click="handleRowClick"
  >
    <template #is_completed="{ row }">
      <t-tag v-if="row.is_completed" theme="success" variant="light">已完成</t-tag>
      <t-tag v-else theme="warning" variant="light">未完成</t-tag>
    </template>
  </t-table>
</template>

<script setup lang="ts">
import type { ProcessItem } from '../types';

const props = defineProps<{
  processes: ProcessItem[];
  selectedId: number | null;
  loading?: boolean;
}>();

/** 点击行进入编辑；再次点击同一行则退出编辑（回传 null）。 */
const emit = defineEmits<{ select: [process: ProcessItem | null] }>();

const columns = [
  { colKey: 'location_detail', title: '部位', width: 160, ellipsis: true },
  { colKey: 'process_date', title: '施工日期', width: 110 },
  { colKey: 'is_completed', title: '状态', width: 96 },
  { colKey: 'inspection_code', title: '报验单号', width: 175, ellipsis: true },
  { colKey: 'remarks', title: '备注', ellipsis: true },
];

// TDesign 的行回调给出的是通用 TableRowData，这里按本组件的行类型收窄。
const rowClassName = (context: { row: unknown }) => {
  const row = context.row as ProcessItem;
  return row.id === props.selectedId ? 'is-selected-row' : '';
};

const handleRowClick = (context: { row: unknown }) => {
  const item = context.row as ProcessItem;
  // 点已选中的行 = 退出编辑模式，回到下方表单的「新增」状态
  emit('select', item.id === props.selectedId ? null : item);
};
</script>
