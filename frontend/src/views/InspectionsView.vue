<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue';
import {
  Collapse as TCollapse,
  CollapsePanel as TCollapsePanel,
  MessagePlugin,
  SelectInput as TSelectInput,
} from 'tdesign-vue-next';

import {
  createInspectionRecord,
  deleteInspectionRecord,
  getInspectionGuide,
  listInspectionRecords,
  updateInspectionRecord,
} from '../api/inspections';
import DateInput from '../components/DateInput.vue';
import Field from '../components/Field.vue';
import { useProjectNavigation } from '../composables/useProjectNavigation';
import { useProjectStore } from '../stores/project';
import type { InspectionGuide, InspectionRecord, InspectionRecordPatch } from '../types';

/**
 * 送检管理：送检记录 + 送检指南（YAML 生成）。
 *
 * 数据全部按项目隔离：切项目即重新拉取，不存在跨项目缓存。
 * - 送检记录存数据库（inspection_records），表格内联编辑，改完即 PATCH；
 * - 送检指南由后端读取 `backend/app/inspection_guide.yaml` 生成，
 */
const projectStore = useProjectStore();
const { effectiveProjectId } = useProjectNavigation();

const projectName = computed(
  () =>
    projectStore.current?.name ??
    projectStore.projects.find((item) => item.id === effectiveProjectId.value)?.name ??
    '',
);

// ---------- 送检记录 ----------
const records = ref<InspectionRecord[]>([]);
const recordsLoading = ref(false);
/** 正在保存的行 id：只用来禁用该行编辑，避免连点重复提交 */
const savingId = ref<number | null>(null);

const RESULT_OPTIONS = ['合格', '不合格'];

/** 每页 10 条，可选 10 / 20 / 50 */
const PAGE_SIZE_OPTIONS = [10, 20, 50];
const pageNo = ref(1);
const pageSize = ref(10);

const recordColumns = [
  { colKey: 'index', title: '序号', width: 64 },
  { colKey: 'project', title: '送检项目', width: 176 },
  { colKey: 'send_date', title: '送检日期', width: 200 },
  { colKey: 'report_date', title: '报告日期', width: 200 },
  { colKey: 'report_no', title: '报告编号', width: 150 },
  { colKey: 'result', title: '结果', width: 170 },
  { colKey: 'remark', title: '备注', minWidth: 100 },
  { colKey: 'op', title: '操作', width: 70 },
];

const total = computed(() => records.value.length);
/** 前端分页：数据进来后本地切片，翻页 */
const pagedRecords = computed(() => {
  const start = (pageNo.value - 1) * pageSize.value;
  return records.value.slice(start, start + pageSize.value);
});

const rowNumber = (rowIndex: number) => (pageNo.value - 1) * pageSize.value + rowIndex + 1;

const clampPage = () => {
  const maxPage = Math.max(1, Math.ceil(total.value / pageSize.value));
  if (pageNo.value > maxPage) pageNo.value = maxPage;
};

const handlePageChange = (current: number) => {
  pageNo.value = current;
};

const handlePageSizeChange = (size: number) => {
  pageSize.value = size;
  pageNo.value = 1;
};

const loadRecords = async (projectId: number) => {
  recordsLoading.value = true;
  try {
    records.value = await listInspectionRecords(projectId);
    clampPage();
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  } finally {
    recordsLoading.value = false;
  }
};

const lastSaved = new Map<string, string>();
const snapshotKey = (row: InspectionRecord, key: string) => `${row.id}:${key}`;

const saveCell = async (
  row: InspectionRecord,
  key: keyof InspectionRecordPatch,
  value: string | null,
) => {
  if ((row[key] ?? '') === (value ?? '')) return;
  savingId.value = row.id;
  try {
    const updated = await updateInspectionRecord(row.id, {
      [key]: value,
    } as InspectionRecordPatch);
    Object.assign(row, updated);
    lastSaved.set(snapshotKey(row, key), String(updated[key] ?? ''));
  } catch (err) {
    MessagePlugin.error((err as Error).message);
    if (effectiveProjectId.value) await loadRecords(effectiveProjectId.value);
  } finally {
    savingId.value = null;
  }
};

const commitCell = async (
  row: InspectionRecord,
  key: keyof InspectionRecordPatch,
  explicitValue?: string | null,
) => {
  if (explicitValue !== undefined) row[key] = explicitValue;
  const value = String(row[key] ?? '');
  if (key === 'project' && !value.trim()) {
    MessagePlugin.warning('送检项目不能为空');
    if (effectiveProjectId.value) await loadRecords(effectiveProjectId.value);
    return;
  }
  if (lastSaved.get(snapshotKey(row, key)) === value) return;
  savingId.value = row.id;
  try {
    const updated = await updateInspectionRecord(row.id, {
      [key]: value,
    } as InspectionRecordPatch);
    Object.assign(row, updated);
    lastSaved.set(snapshotKey(row, key), String(updated[key] ?? ''));
  } catch (err) {
    MessagePlugin.error((err as Error).message);
    if (effectiveProjectId.value) await loadRecords(effectiveProjectId.value);
  } finally {
    savingId.value = null;
  }
};

const handleDeleteRecord = async (row: InspectionRecord) => {
  try {
    await deleteInspectionRecord(row.id);
    MessagePlugin.success('已删除该送检记录');
    if (effectiveProjectId.value) await loadRecords(effectiveProjectId.value);
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  }
};

// ---------- 添加记录 ----------
const addVisible = ref(false);
const adding = ref(false);
const addForm = reactive<{ project: string; send_date: string | null }>({
  project: '',
  send_date: null,
});

const openAdd = () => {
  addForm.project = '';
  addForm.send_date = null;
  addVisible.value = true;
};

const submitAdd = async () => {
  const pid = effectiveProjectId.value;
  if (!pid) return;
  const name = addForm.project.trim();
  if (!name) {
    MessagePlugin.warning('请填写送检项目');
    return;
  }
  adding.value = true;
  try {
    await createInspectionRecord({ project_id: pid, project: name, send_date: addForm.send_date });
    MessagePlugin.success('已添加送检记录，报告信息可直接在表格里填写');
    addVisible.value = false;
    pageNo.value = 1;
    await loadRecords(pid);
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  } finally {
    adding.value = false;
  }
};

// ---------- 送检指南（YAML） ----------
const guide = ref<InspectionGuide | null>(null);
const guideLoading = ref(false);
const activePanels = ref<string[]>([]);

const guideColumns = [
  { colKey: 'category', title: '类别', width: 110, ellipsis: true },
  { colKey: 'project', title: '送检项目', width: 150, ellipsis: true },
  { colKey: 'item', title: '检测项目', width: 190, ellipsis: true },
  { colKey: 'sample_count', title: '样品数量', width: 263, ellipsis: true },
  { colKey: 'standard', title: '规范标准', width: 160, ellipsis: true },
  { colKey: 'remark', title: '备注', minWidth: 120, ellipsis: true },
  { colKey: 'op', title: '操作', width: 70 },
];

/**
 * 送检指南查询：SelectInput 只负责「输入 → 模糊补全候选项」，
 * 默认不展示任何选项（避免几十条选项糊在弹层里）。
 */
const guideKeyword = ref('');
const guideApplied = ref('');
const guidePopupVisible = ref(false);

const guideAllRows = computed(() => guide.value?.rows ?? []);

/** 候选项 = 指南里出现过的类别 + 送检项目（去重，类别排在前面） */
const guideProjectOptions = computed(() =>
  Array.from(
    new Set([
      ...guideAllRows.value.map((row) => row.category),
      ...guideAllRows.value.map((row) => row.project),
    ].filter(Boolean)),
  ),
);

const guideSuggestions = computed(() => {
  const keyword = guideKeyword.value.trim().toLowerCase();
  if (!keyword) return [];
  return guideProjectOptions.value
    .filter((option) => option.toLowerCase().includes(keyword))
    .slice(0, 10);
});

/** 关键字同时匹配「类别」和「送检项目」 */
const guideRows = computed(() => {
  const keyword = guideApplied.value.trim().toLowerCase();
  if (!keyword) return guideAllRows.value;
  return guideAllRows.value.filter(
    (row) =>
      (row.category || '').toLowerCase().includes(keyword) ||
      (row.project || '').toLowerCase().includes(keyword),
  );
});

/** 送检指南独立分页：与上方「送检记录」的 pageNo/pageSize 互不干扰 */
const guidePageNo = ref(1);
const guidePageSize = ref(10);
const guideTotal = computed(() => guideRows.value.length);
const pagedGuideRows = computed(() => {
  const start = (guidePageNo.value - 1) * guidePageSize.value;
  return guideRows.value.slice(start, start + guidePageSize.value);
});

const clampGuidePage = () => {
  const maxPage = Math.max(1, Math.ceil(guideTotal.value / guidePageSize.value));
  if (guidePageNo.value > maxPage) guidePageNo.value = maxPage;
};

const handleGuidePageChange = (current: number) => {
  guidePageNo.value = current;
};

const handleGuidePageSizeChange = (size: number) => {
  guidePageSize.value = size;
  guidePageNo.value = 1;
};

const handleGuideInput = (value: string) => {
  guideKeyword.value = value || '';
  guidePopupVisible.value = guideSuggestions.value.length > 0;
};

const handleGuidePopupVisible = (visible: boolean) => {
  // 用户点输入框但还没输入时不弹层
  guidePopupVisible.value = visible && guideSuggestions.value.length > 0;
};

const pickGuideProject = (value: string) => {
  guideKeyword.value = value;
  guidePopupVisible.value = false;
};

/** 「查看」弹窗：完整展示一条送检要求 */
const detailVisible = ref(false);
const detailRow = ref<InspectionGuide['rows'][number] | null>(null);

const openGuideDetail = (row: InspectionGuide['rows'][number]) => {
  detailRow.value = row;
  detailVisible.value = true;
};

const applyGuideQuery = () => {
  guideApplied.value = guideKeyword.value.trim();
  guidePageNo.value = 1;
  guidePopupVisible.value = false;
};

const resetGuideQuery = () => {
  guideKeyword.value = '';
  guideApplied.value = '';
  guidePageNo.value = 1;
  guidePopupVisible.value = false;
};

const loadGuide = async (projectId: number, refresh = false) => {
  guideLoading.value = true;
  try {
    guide.value = await getInspectionGuide(projectId, refresh);
    resetGuideQuery();
    clampGuidePage();
    if (refresh && guide.value.error) MessagePlugin.error(guide.value.error);
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  } finally {
    guideLoading.value = false;
  }
};

const refreshGuide = async () => {
  if (!effectiveProjectId.value) return;
  await loadGuide(effectiveProjectId.value, true);
  MessagePlugin.success('已重新读取送检指南');
};

/** 后端返回 ISO 时间，页面只显示到分钟 */
const formatTime = (value: string | null) => (value ? value.replace('T', ' ').slice(0, 16) : '—');

// 项目切换 → 记录与指南都重新拉（指南命中缓存时只有 1 次轻量请求）
watch(
  effectiveProjectId,
  async (projectId) => {
    if (projectId === null) {
      records.value = [];
      guide.value = null;
      return;
    }
    pageNo.value = 1;
    guidePageNo.value = 1;
    await Promise.all([loadRecords(projectId), loadGuide(projectId)]);
  },
  { immediate: true },
);
</script>

<template>

  <section class="inspections-page">
    <h3 class="section-title">
      <span class="section-title__text">送检记录</span>
      <span class="inspections-page__title-right">
        <span v-if="projectName" class="inspections-page__scope">
          当前项目：{{ projectName }}
        </span>
        <t-button
          theme="primary"
          variant="outline"
          :disabled="!effectiveProjectId"
          @click="openAdd"
        >
          添加记录
        </t-button>
      </span>
    </h3>

    <!-- 上部：已送检记录 -->
    <t-table
      row-key="id"
      size="small"
      hover
      bordered
      :data="pagedRecords"
      :columns="recordColumns"
      :loading="recordsLoading"
      empty="暂无送检记录，点击「添加记录」进行添加"
    >
      <template #index="{ rowIndex }">{{ rowNumber(rowIndex) }}</template>

      <template #project="{ row }">
        <t-input
          class="cell-edit"
          v-model="row.project"
          borderless
          size="small"
          placeholder="送检项目"
          @blur="commitCell(row, 'project')"
          @enter="commitCell(row, 'project')"
        />
      </template>

      <template #send_date="{ row }">
        <DateInput
          :value="row.send_date"
          placeholder="选择日期"
          @change="(value: string | null) => saveCell(row, 'send_date', value)"
        />
      </template>

      <template #report_date="{ row }">
        <DateInput
          :value="row.report_date"
          placeholder="选择日期"
          @change="(value: string | null) => saveCell(row, 'report_date', value)"
        />
      </template>

      <template #report_no="{ row }">
        <t-input
          class="cell-edit"
          v-model="row.report_no"
          borderless
          size="small"
          placeholder="填写报告编号"
          @blur="commitCell(row, 'report_no')"
          @enter="commitCell(row, 'report_no')"
        />
      </template>

      <template #result="{ row }">
        <t-radio-group
          v-model="row.result"
          size="small"
          :disabled="savingId === row.id"
          @change="(value: unknown) => commitCell(row, 'result', String(value ?? ''))"
        >
          <t-radio v-for="option in RESULT_OPTIONS" :key="option" :value="option">
            {{ option }}
          </t-radio>
        </t-radio-group>
      </template>

      <template #remark="{ row }">
        <t-input
          class="cell-edit"
          v-model="row.remark"
          borderless
          size="small"
          placeholder="备注"
          @blur="commitCell(row, 'remark')"
          @enter="commitCell(row, 'remark')"
        />
      </template>

      <template #op="{ row }">
        <t-popconfirm content="确认删除该送检记录？" @confirm="handleDeleteRecord(row)">
          <t-button variant="text" size="small" theme="danger">删除</t-button>
        </t-popconfirm>
      </template>
    </t-table>

    <!-- 分页：每页 10 条，可选 10 / 20 / 50 -->
    <div v-if="total > 0" class="inspections-page__pager">
      <t-pagination
        :current="pageNo"
        :page-size="pageSize"
        :total="total"
        :page-size-options="PAGE_SIZE_OPTIONS"
        show-page-size
        @current-change="handlePageChange"
        @page-size-change="handlePageSizeChange"
      />
    </div>

    <!-- 下部：送检指南（后端读 YAML 生成，YAML 未改动时复用缓存），默认收起 -->
    <TCollapse v-model="activePanels" class="inspections-page__guide">
      <TCollapsePanel value="guide" header="送检指南">
        <div class="inspections-page__guide-head">
          <span>
            <template v-if="guide">
              最后更新：
              {{ formatTime(guide.generated_at) }}
            </template>
          </span>
          <t-button
            variant="text"
            size="small"
            :loading="guideLoading"
            :disabled="!effectiveProjectId"
            @click="refreshGuide"
          >
            重新读取
          </t-button>
        </div>

        <t-alert
          v-if="guide?.error"
          theme="error"
          :message="guide.error"
          style="margin-bottom: 8px"
        />

        <!-- 查询：SelectInput 输入即模糊补全，默认不显示选项；点「查询」才过滤 -->
        <div class="guide-query">
          <TSelectInput
            v-model:input-value="guideKeyword"
            class="guide-query__input"
            :value="guideKeyword"
            :allow-input="true"
            :popup-visible="guidePopupVisible"
            placeholder="输入类别 / 送检项目，自动匹配"
            clearable
            @input-change="handleGuideInput"
            @popup-visible-change="handleGuidePopupVisible"
            @enter="applyGuideQuery"
          >
            <template #panel>
              <ul class="guide-query__options">
                <li
                  v-for="item in guideSuggestions"
                  :key="item"
                  @click="pickGuideProject(item)"
                >
                  {{ item }}
                </li>
              </ul>
            </template>
          </TSelectInput>
          <t-button theme="primary" @click="applyGuideQuery">查询</t-button>
          <t-button variant="outline" @click="resetGuideQuery">重置</t-button>
          <span v-if="guideApplied" class="guide-query__hint">
            已筛选「{{ guideApplied }}」，共 {{ guideRows.length }} 条
          </span>
        </div>

        <t-table
          row-key="item"
          size="small"
          hover
          bordered
          :data="pagedGuideRows"
          :columns="guideColumns"
          :loading="guideLoading"
          empty="暂无送检指南数据（在 inspection_guide.yaml 里补充）"
        >
          <template #op="{ row }">
            <t-button variant="text" size="small" @click="openGuideDetail(row)">
              查看
            </t-button>
          </template>
        </t-table>

        <!-- 指南分页：每页 10 条，可选 10 / 20 / 50；查询后自动回到第 1 页 -->
        <div v-if="guideTotal > 0" class="inspections-page__pager">
          <t-pagination
            :current="guidePageNo"
            :page-size="guidePageSize"
            :total="guideTotal"
            :page-size-options="PAGE_SIZE_OPTIONS"
            show-page-size
            @current-change="handleGuidePageChange"
            @page-size-change="handleGuidePageSizeChange"
          />
        </div>
      </TCollapsePanel>
    </TCollapse>
  </section>

  <!-- 添加送检记录 -->
  <t-dialog v-model:visible="addVisible" header="添加送检记录" :width="460">
    <div class="dialog-rows">
      <Field label="送检项目">
        <t-input v-model="addForm.project" placeholder="送检项目 / 材料名称" />
      </Field>
      <Field label="送检日期">
        <DateInput
          :value="addForm.send_date"
          placeholder="选择送检日期"
          @change="(value: string | null) => (addForm.send_date = value)"
        />
      </Field>
    </div>
    <template #footer>
      <t-space>
        <t-button variant="outline" :disabled="adding" @click="addVisible = false">
          取消
        </t-button>
        <t-button theme="primary" :loading="adding" @click="submitAdd">添加</t-button>
      </t-space>
    </template>
  </t-dialog>

  <!-- 送检要求详情 -->
  <t-dialog v-model:visible="detailVisible" header="送检要求" :width="560" :footer="false">
    <div v-if="detailRow" class="guide-detail">
      <div class="guide-detail__row">
        <span class="guide-detail__label">类别</span>
        <span class="guide-detail__value">{{ detailRow.category || '—' }}</span>
      </div>
      <div class="guide-detail__row">
        <span class="guide-detail__label">送检项目</span>
        <span class="guide-detail__value">{{ detailRow.project || '—' }}</span>
      </div>
      <div class="guide-detail__row">
        <span class="guide-detail__label">检测项目</span>
        <span class="guide-detail__value">{{ detailRow.item || '—' }}</span>
      </div>
      <div class="guide-detail__row">
        <span class="guide-detail__label">样品数量</span>
        <span class="guide-detail__value">{{ detailRow.sample_count || '—' }}</span>
      </div>
      <div class="guide-detail__row">
        <span class="guide-detail__label">规范标准</span>
        <span class="guide-detail__value">{{ detailRow.standard || '—' }}</span>
      </div>
      <div class="guide-detail__row">
        <span class="guide-detail__label">备注</span>
        <span class="guide-detail__value">{{ detailRow.remark || '—' }}</span>
      </div>
    </div>
    <template #footer>
      <t-button variant="outline" @click="detailVisible = false">关闭</t-button>
    </template>
  </t-dialog>
</template>

<style scoped>

.inspections-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.inspections-page__scope {
  font-size: 12px;
  font-weight: 400;
  color: var(--td-text-color-placeholder, rgba(0, 0, 0, 0.4));
}

.inspections-page__title-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.inspections-page__guide {
  margin-top: 4px;
}

.inspections-page__guide-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
  font-size: 12px;
  color: var(--td-text-color-placeholder, rgba(0, 0, 0, 0.4));
}


.inspections-page :deep(.t-table .t-radio-group) {
  display: flex;
  flex-direction: row;
  flex-wrap: nowrap;
  align-items: center;
  gap: 10px;
}

/* 表格里的单选：TDesign 默认把圆点和文字排成上下两行，这里改回一行 */
.inspections-page :deep(.t-table .t-radio) {
  display: inline-flex;
  align-items: center;
  height: auto;
}

.inspections-page :deep(.t-table .t-radio + .t-radio) {
  margin-left: 0;
}


.inspections-page :deep(.cell-edit .t-input) {
  padding-left: 4px;
  border-radius: 2px;
}

.inspections-page :deep(.cell-edit:hover .t-input),
.inspections-page :deep(.cell-edit .t-input:focus-within) {
  background: var(--td-bg-color-container-hover, #f3f3f3);
}


.inspections-page__pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

/* 送检指南查询条 */
.guide-query {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.guide-query__input {
  width: 260px;
}

.guide-query__hint {
  font-size: 12px;
  color: var(--td-text-color-placeholder, rgba(0, 0, 0, 0.4));
}

/* SelectInput 的候选面板 */
.guide-query__options {
  max-height: 220px;
  padding: 4px 0;
  margin: 0;
  overflow-y: auto;
  list-style: none;
}

.guide-query__options li {
  padding: 6px 12px;
  font-size: 13px;
  cursor: pointer;
}

.guide-query__options li:hover {
  background: var(--td-bg-color-container-hover, #f3f3f3);
}

/* 送检要求详情弹窗 */
.guide-detail {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 4px 0;
}

.guide-detail__row {
  display: flex;
  gap: 12px;
  font-size: 13px;
  line-height: 1.7;
}

.guide-detail__label {
  flex: 0 0 76px;
  color: var(--td-text-color-placeholder, rgba(0, 0, 0, 0.4));
}

.guide-detail__value {
  flex: 1;
  min-width: 0;
  word-break: break-word;
  white-space: pre-wrap;
}
</style>
