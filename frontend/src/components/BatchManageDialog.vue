<template>
  <t-dialog :visible="visible" :header="TITLES[itemType]" :width="760" @close="emit('close')">
    <div class="batch-grid" :style="{ gridTemplateColumns: gridTemplate }">
      <div v-for="text in headCells" :key="text" class="batch-grid__head">{{ text }}</div>
    </div>

    <div v-if="loading" class="batch-grid__empty">加载中…</div>
    <div v-else-if="rows.length === 0" class="batch-grid__empty">
      暂无数据，点击下方「添加一行」新建
    </div>
    <div v-else style="display: flex; flex-direction: column; gap: 8px; margin-top: 8px">
      <div
        v-for="row in rows"
        :key="row.key"
        class="batch-grid"
        :style="{ gridTemplateColumns: gridTemplate }"
      >
        <t-input v-model="row.name" placeholder="必填" />

        <template v-if="itemType === 'unit'">
          <t-input v-model="row.code" />
          <div class="batch-grid__actions">
            <t-popconfirm theme="danger" content="确认删除此行？" @confirm="removeRow(row)">
              <t-button variant="text" theme="danger" shape="square">
                <template #icon><DeleteIcon /></template>
              </t-button>
            </t-popconfirm>
          </div>
        </template>

        <template v-else-if="itemType === 'division'">
          <t-input v-model="row.code" />
          <DateInput :value="row.startDate" @change="row.startDate = $event" />
          <DateInput :value="row.endDate" @change="row.endDate = $event" />
          <div class="batch-grid__actions">
            <t-popconfirm theme="danger" content="确认删除此行？" @confirm="removeRow(row)">
              <t-button variant="text" theme="danger" shape="square">
                <template #icon><DeleteIcon /></template>
              </t-button>
            </t-popconfirm>
          </div>
        </template>

        <template v-else>
          <t-input v-model="row.unitCode" />
          <t-input v-model="row.code" />
          <DateInput :value="row.inspectionDate" @change="row.inspectionDate = $event" />
          <div class="batch-grid__actions">
            <t-popconfirm theme="danger" content="确认删除此行？" @confirm="removeRow(row)">
              <t-button variant="text" theme="danger" shape="square">
                <template #icon><DeleteIcon /></template>
              </t-button>
            </t-popconfirm>
          </div>
        </template>
      </div>
    </div>

    <div style="margin-top: 12px">
      <t-button variant="outline" @click="addRow">添加一行</t-button>
    </div>

    <template #footer>
      <t-space>
        <t-button variant="outline" @click="emit('close')">取消</t-button>
        <t-button theme="primary" :loading="saving" @click="handleSave">保存全部</t-button>
      </t-space>
    </template>
  </t-dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { MessagePlugin } from 'tdesign-vue-next';

import {
  createCell,
  createDivision,
  createUnit,
  deleteCell,
  deleteDivision,
  deleteUnit,
  listCells,
  listDivisions,
  listUnits,
  updateCell,
  updateDivision,
  updateUnit,
} from '../api/hierarchy';
import { useApi } from '../composables/useApi';
import type { BatchItemType } from '../types';
import DateInput from './DateInput.vue';
import { icons } from './icons';

interface BatchRow {
  key: string;
  id?: number;
  name: string;
  code: string;
  unitCode: string;
  startDate: string | null;
  endDate: string | null;
  inspectionDate: string | null;
}

const props = defineProps<{
  visible: boolean;
  itemType: BatchItemType;
  parentId: number | null;
}>();
const emit = defineEmits<{ close: []; saved: [] }>();

const TITLES: Record<BatchItemType, string> = {
  unit: '批量管理单位工程',
  division: '批量管理分部工程',
  cell: '批量管理单元工程',
};

const DeleteIcon = icons.delete;

let rowSeed = 0;
const nextKey = () => {
  rowSeed += 1;
  return `new-${rowSeed}`;
};

/** 批量管理弹窗：行内编辑 + 新增 + 删除，一次性保存。 */
const rowsState = useApi<BatchRow[]>(
  async () => {
    const parentId = props.parentId;
    // 关闭状态下不请求：否则每次关弹窗都会多打一次列表接口
    if (!props.visible || !parentId) return [];
    if (props.itemType === 'unit') {
      const list = await listUnits(parentId);
      return list.map((item) => ({
        key: `id-${item.id}`,
        id: item.id,
        name: item.name ?? '',
        code: item.code ?? '',
        unitCode: '',
        startDate: null,
        endDate: null,
        inspectionDate: null,
      }));
    }
    if (props.itemType === 'division') {
      const list = await listDivisions(parentId);
      return list.map((item) => ({
        key: `id-${item.id}`,
        id: item.id,
        name: item.name ?? '',
        code: item.code ?? '',
        unitCode: '',
        startDate: item.start_date,
        endDate: item.end_date,
        inspectionDate: null,
      }));
    }
    const list = await listCells(parentId);
    return list.map((item) => ({
      key: `id-${item.id}`,
      id: item.id,
      name: item.name ?? '',
      code: item.code ?? '',
      unitCode: item.unit_code ?? '',
      startDate: null,
      endDate: null,
      inspectionDate: item.inspection_date,
    }));
  },
  [],
  () => [props.visible, props.itemType, props.parentId],
);

const rows = ref<BatchRow[]>([]);
const deletedIds = ref<number[]>([]);
const saving = ref(false);

const loading = computed(() => rowsState.loading.value);

const gridTemplate = computed(() =>
  props.itemType === 'unit'
    ? '1fr 140px 56px'
    : props.itemType === 'division'
      ? '1fr 120px 150px 150px 56px'
      : '1fr 110px 110px 150px 56px',
);

const headCells = computed(() =>
  props.itemType === 'unit'
    ? ['名称', '编号', '操作']
    : props.itemType === 'division'
      ? ['名称', '分部编号', '开工日期', '完工日期', '操作']
      : ['名称', '单元编号', '报验单号', '报验日期', '操作'],
);

// 取到最新数据后重置本地行（克隆一份，避免行内编辑直接改到缓存的接口数据）。
watch(
  rowsState.data,
  (value) => {
    rows.value = value.map((row) => ({ ...row }));
    deletedIds.value = [];
  },
  { immediate: true },
);

const addRow = () => {
  rows.value = [
    ...rows.value,
    {
      key: nextKey(),
      name: '',
      code: '',
      unitCode: '',
      startDate: null,
      endDate: null,
      inspectionDate: null,
    },
  ];
};

const removeRow = (row: BatchRow) => {
  rows.value = rows.value.filter((item) => item.key !== row.key);
  if (row.id) deletedIds.value = [...deletedIds.value, row.id];
};

const handleSave = async () => {
  const parentId = props.parentId;
  if (!parentId) return;
  const itemType = props.itemType;
  saving.value = true;
  try {
    for (const id of deletedIds.value) {
      if (itemType === 'unit') await deleteUnit(id);
      else if (itemType === 'division') await deleteDivision(id);
      else await deleteCell(id);
    }

    for (const row of rows.value) {
      const name = row.name.trim();
      if (!name) continue;
      if (row.id) {
        if (itemType === 'unit') {
          await updateUnit(row.id, { name, code: row.code });
        } else if (itemType === 'division') {
          await updateDivision(row.id, {
            name,
            code: row.code,
            start_date: row.startDate || null,
            end_date: row.endDate || null,
          });
        } else {
          await updateCell(row.id, {
            name,
            unit_code: row.unitCode,
            code: row.code,
            inspection_date: row.inspectionDate || null,
          });
        }
      } else {
        if (itemType === 'unit') {
          await createUnit({ project_id: parentId, name, code: row.code });
        } else if (itemType === 'division') {
          await createDivision({
            unit_id: parentId,
            name,
            code: row.code,
            start_date: row.startDate || null,
            end_date: row.endDate || null,
          });
        } else {
          await createCell({
            division_id: parentId,
            name,
            unit_code: row.unitCode,
            code: row.code,
            inspection_date: row.inspectionDate || null,
          });
        }
      }
    }

    MessagePlugin.success('保存成功');
    emit('saved');
    emit('close');
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  } finally {
    saving.value = false;
  }
};
</script>
