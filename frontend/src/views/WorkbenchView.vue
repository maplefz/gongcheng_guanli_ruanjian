<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { MessagePlugin } from 'tdesign-vue-next';

import { createCell, createDivision, listCells, listProcesses } from '../api/hierarchy';
import BatchManageDialog from '../components/BatchManageDialog.vue';
import DateInput from '../components/DateInput.vue';
import Field from '../components/Field.vue';
import ProcessForm from '../components/ProcessForm.vue';
import ProcessTable from '../components/ProcessTable.vue';
import { useApi } from '../composables/useApi';
import { useProjectNavigation } from '../composables/useProjectNavigation';
import { useNavActionsStore } from '../stores/navActions';
import { useProjectStore } from '../stores/project';
import type { BatchItemType, Cell, ProcessItem } from '../types';

/** 单元工程下拉项文案：名称 +（单元编号）。 */
const cellLabel = (cell: Cell) =>
  `${cell.name || `#${cell.id}`}${cell.unit_code ? `（${cell.unit_code}）` : ''}`;

const projectStore = useProjectStore();
const {
  projectId,
  unitId,
  divisionId,
  cellId,
  effectiveProjectId,
  effectiveUnitId,
  hierarchy,
  goToProject,
  goToUnit,
  goToDivision,
  goToCell,
} = useProjectNavigation();

// 模板沿用既有命名，减少改动面
const selectedUnitId = unitId;
const selectedDivisionId = divisionId;
const selectedCellId = cellId;

// ---------- 数据加载 ----------
// 单位工程 / 分部工程由 hierarchy store 统一持有（三页共用侧栏），本页只订阅；
// 单元工程与工序是本页专属数据，仍用 useApi 就地加载。
const cellsState = useApi<Cell[]>(
  () => (selectedDivisionId.value ? listCells(selectedDivisionId.value) : Promise.resolve([])),
  [],
  () => [selectedDivisionId.value],
  { resetOnChange: true },
);

const processesState = useApi<ProcessItem[]>(
  () => (selectedCellId.value ? listProcesses(selectedCellId.value) : Promise.resolve([])),
  [],
  () => [selectedCellId.value],
  { resetOnChange: true },
);
const processesLoading = computed(() => processesState.loading.value);

const units = computed(() => hierarchy.units);
const divisions = computed(() => hierarchy.divisions);
const cells = computed(() => cellsState.data.value);
const processes = computed(() => processesState.data.value);

// 「导入项目划分」的入口在全局顶栏，导入成功后由顶栏发信号，本页据此刷新单元工程
watch(
  () => hierarchy.importVersion,
  () => cellsState.reload(),
);

const selectedDivision = computed(
  () => divisions.value.find((item) => item.id === selectedDivisionId.value) ?? null,
);
const selectedDivisionSubtitle = computed(() => {
  const division = selectedDivision.value;
  if (!division) return '';
  return `${division.name ?? ''}${division.code ? `（${division.code}）` : ''}`;
});

const selectedCell = computed(
  () => cells.value.find((item) => item.id === selectedCellId.value) ?? null,
);
const processPanelSubtitle = computed(() => {
  const cell = selectedCell.value;
  if (!cell) return '';
  return `${cell.name ?? ''}${cell.unit_code ? `（${cell.unit_code}）` : ''} · 报验单号： ${cell.code || '未报验'}`;
});

/** 当前选中的工序 id：不进 URL 的本地状态，切换单元工程时清空。 */
const selectedProcessId = ref<number | null>(null);
const selectedProcess = computed(
  () => processes.value.find((item) => item.id === selectedProcessId.value) ?? null,
);

const handleProcessSelect = (process: ProcessItem | null) => {
  selectedProcessId.value = process ? process.id : null;
};

const handleProcessesSaved = () => {
  processesState.reload();
};

// 单元工程下拉面板顶部的搜索关键字
const cellSearch = ref('');

// ---------- 失效链接回落：URL 里的 id 不存在（被删除 / 链接过期）则退回上一级 ----------
watch(
  [() => projectStore.projects, projectId, () => projectStore.currentError],
  () => {
    if (projectStore.projects.length === 0) return;
    if (projectId.value === null) {
      goToProject(projectStore.projects[0].id, true);
      return;
    }
    // 项目列表里没有该 id，且按 id 取详情也失败 → 判定为失效链接
    if (
      !projectStore.projects.some((item) => item.id === projectId.value) &&
      projectStore.currentError
    ) {
      goToProject(projectStore.projects[0].id, true);
    }
  },
);

// 单位工程失效：必须「当前项目的数据确实加载成功」才判断，
// 否则会把网络错误误判成 id 不存在，把用户从深链踢回上一级。
watch(
  [() => hierarchy.unitsLoadedFor, () => hierarchy.unitsLoading, () => hierarchy.units, selectedUnitId],
  () => {
    if (hierarchy.unitsLoading) return;
    if (selectedUnitId.value === null) return;
    if (hierarchy.unitsLoadedFor !== effectiveProjectId.value) return;
    if (!hierarchy.units.some((item) => item.id === selectedUnitId.value)) goToUnit(null);
  },
);

// 分部工程失效：同理
watch(
  [
    () => hierarchy.divisionsLoadedFor,
    () => hierarchy.divisionsLoading,
    () => hierarchy.divisions,
    selectedDivisionId,
  ],
  () => {
    if (hierarchy.divisionsLoading) return;
    if (selectedDivisionId.value === null) return;
    if (hierarchy.divisionsLoadedFor !== effectiveUnitId.value) return;
    if (!hierarchy.divisions.some((item) => item.id === selectedDivisionId.value)) {
      goToDivision(null);
    }
  },
);

watch([cellsState.loaded, cellsState.loading, cellsState.data, selectedCellId], () => {
  if (!cellsState.loaded.value || cellsState.loading.value || selectedCellId.value === null) return;
  if (!cellsState.data.value.some((item) => item.id === selectedCellId.value)) goToCell(null);
});

// 点击分部工程后，单元工程下拉默认直接选中第一个选项（未选中任何单元时才自动选）。
watch(
  [cellsState.loaded, cellsState.loading, cellsState.data, selectedDivisionId, selectedCellId],
  () => {
    if (!cellsState.loaded.value || cellsState.loading.value || selectedDivisionId.value === null)
      return;
    if (selectedCellId.value !== null) return;
    const first = cellsState.data.value[0];
    if (first) goToCell(first.id);
  },
);

// 层级本身由 URL 决定，这里只清理不进入 URL 的本地状态。
watch(selectedDivisionId, () => {
  cellSearch.value = '';
});

// 切换单元工程 → 清空选中工序（对应 React 版 useEffect([selectedCellId])）。
watch(selectedCellId, () => {
  selectedProcessId.value = null;
});

// 工序列表刷新后，若选中的工序已不存在则退出编辑状态。
watch([processesLoading, processesState.data, selectedProcessId], () => {
  if (processesLoading.value) return;
  if (
    selectedProcessId.value !== null &&
    !processesState.data.value.some((item) => item.id === selectedProcessId.value)
  ) {
    selectedProcessId.value = null;
  }
});

// 导航（goToProject / goToUnit / goToDivision / goToCell / goToTools / goToSettings）
// 与侧栏菜单逻辑已移入 composables/useProjectNavigation 与 components/ProjectNav。

// ---------- 单元工程下拉 ----------
const cellOptions = computed(() => {
  const keyword = cellSearch.value.trim().toLowerCase();
  return cells.value
    .filter((cell) => {
      if (!keyword) return true;
      const text = `${cell.name ?? ''} ${cell.unit_code ?? ''} ${cell.code ?? ''}`;
      return text.toLowerCase().includes(keyword);
    })
    .map((cell) => ({ label: cellLabel(cell), value: cell.id }));
});

/** 清空（clearable）时 TDesign 可能回传 undefined / null / 空串，统一当作「取消选择」。 */
const handleCellChange = (value: unknown) => {
  if (value === undefined || value === null || value === '') {
    goToCell(null);
    return;
  }
  const id = Number(value);
  goToCell(Number.isInteger(id) ? id : null);
};

/** 单元工程下拉面板顶部搜索框的输入回调。 */
const handleCellSearch = (value: unknown) => {
  cellSearch.value = String(value);
};

// ---------- 批量管理 ----------
const batch = ref<{
  visible: boolean;
  itemType: BatchItemType;
  parentId: number | null;
}>({ visible: false, itemType: 'unit', parentId: null });

/** 批量管理：parentId 随层级取（单位→项目、分部→单位、单元→分部）。 */
const openBatch = (itemType: BatchItemType) => {
  const parentId =
    itemType === 'unit'
      ? effectiveProjectId.value
      : itemType === 'division'
        ? selectedUnitId.value
        : selectedDivisionId.value;
  batch.value = { visible: true, itemType, parentId };
};

const handleBatchSaved = () => {
  // 单位 / 分部列表在共享 store 里，保存后强制刷新，侧栏立即同步
  if (batch.value.itemType === 'unit') hierarchy.loadUnits(effectiveProjectId.value, true);
  else if (batch.value.itemType === 'division')
    hierarchy.loadDivisions(effectiveUnitId.value, true);
  else cellsState.reload();
};

// ---------- 新建分部工程 / 新建单元工程 ----------
const addMode = ref<'division' | 'cell' | null>(null);
const addName = ref('');
const addCode = ref('');
const addUnitCode = ref('');
const addStart = ref<string | null>(null);
const addEnd = ref<string | null>(null);
const addInspection = ref<string | null>(null);

/** 用计算属性承接对话框的 v-model:visible：关闭时顺带清空表单（对应 React 的 onClose={resetAdd}）。 */
const addVisible = computed({
  get: () => addMode.value !== null,
  set: (value: boolean) => {
    if (!value) resetAdd();
  },
});

const resetAdd = () => {
  addMode.value = null;
  addName.value = '';
  addCode.value = '';
  addUnitCode.value = '';
  addStart.value = null;
  addEnd.value = null;
  addInspection.value = null;
};

// 侧栏（PageLayout 渲染）的三个操作经 navActions store 转成信号，这里照旧打开本页弹窗
const navActions = useNavActionsStore();
watch(
  () => navActions.counters['manage-unit'],
  () => openBatch('unit'),
);
watch(
  () => navActions.counters['manage-division'],
  () => openBatch('division'),
);
watch(
  () => navActions.counters['create-division'],
  () => {
    addMode.value = 'division';
  },
);

const handleAddSave = async () => {
  const name = addName.value.trim();
  if (!name) {
    MessagePlugin.error('请填写名称');
    return;
  }
  try {
    if (addMode.value === 'division') {
      if (!selectedUnitId.value) return;
      await createDivision({
        unit_id: selectedUnitId.value,
        name,
        code: addCode.value,
        start_date: addStart.value || null,
        end_date: addEnd.value || null,
      });
      hierarchy.loadDivisions(effectiveUnitId.value, true);
    } else if (addMode.value === 'cell') {
      if (!selectedDivisionId.value) return;
      await createCell({
        division_id: selectedDivisionId.value,
        name,
        unit_code: addUnitCode.value,
        code: addCode.value,
        inspection_date: addInspection.value || null,
      });
      cellsState.reload();
    }
    MessagePlugin.success('创建成功');
    resetAdd();
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  }
};

</script>

<template>
  <div v-if="!selectedDivisionId" class="empty-tip">
    请在左侧选择分部工程，以显示单元工程与工序管理
  </div>
  <template v-else>
    <div class="section-title">
      <span class="section-title__text">
        单元工程
        <span class="section-title__sub">{{ selectedDivisionSubtitle }}</span>
      </span>
      <t-space :size="4">
        <t-button variant="outline" @click="addMode = 'cell'">新建</t-button>
        <t-button variant="dashed" @click="openBatch('cell')">管理</t-button>
      </t-space>
    </div>

    <t-select
      class="cell-select"
      style="width: 360px"
      clearable
      placeholder="请选择单元工程"
      empty="暂无匹配的单元工程"
      :value="selectedCellId ?? undefined"
      :options="cellOptions"
      @change="handleCellChange"
    >
      <!-- 面板顶部搜索框：按名称 / 单元编号 / 报验单号过滤，输入时阻止冒泡 -->
      <template #panel-top-content>
        <div class="cell-select__search" @click.stop>
          <t-input
            :value="cellSearch"
            clearable
            placeholder="搜索单元工程名称 / 编号"
            @change="handleCellSearch"
          />
        </div>
      </template>
    </t-select>

    <div v-if="selectedCellId" class="process-panel">
      <div class="section-title">
        <span class="section-title__text">
          工序管理
          <span class="section-title__sub">{{ processPanelSubtitle }}</span>
        </span>
      </div>

      <ProcessTable
        :processes="processes"
        :selected-id="selectedProcessId"
        :loading="processesLoading"
        @select="handleProcessSelect"
      />

      <ProcessForm
        :cell-id="selectedCellId"
        :selected="selectedProcess"
        @saved="handleProcessesSaved"
      />
    </div>
  </template>

  <!-- 批量管理：单位工程 / 分部工程 / 单元工程 共用同一弹窗 -->
  <BatchManageDialog
    :visible="batch.visible"
    :item-type="batch.itemType"
    :parent-id="batch.parentId"
    @close="batch.visible = false"
    @saved="handleBatchSaved"
  />

  <!-- 新建分部工程 / 新建单元工程 -->
  <t-dialog
    v-model:visible="addVisible"
    :header="addMode === 'division' ? '新建分部工程' : '新建单元工程'"
    :width="520"
  >
    <div class="dialog-rows" style="max-height: none">
      <Field :label="addMode === 'division' ? '分部工程名称' : '单元工程名称'">
        <t-input v-model="addName" />
      </Field>
      <Field v-if="addMode === 'cell'" label="单元编号">
        <t-input v-model="addUnitCode" />
      </Field>
      <Field :label="addMode === 'division' ? '分部编号' : '报验单号'">
        <t-input v-model="addCode" />
      </Field>
      <template v-if="addMode === 'division'">
        <Field label="开工日期">
          <DateInput :value="addStart" @change="addStart = $event" />
        </Field>
        <Field label="完工日期">
          <DateInput :value="addEnd" @change="addEnd = $event" />
        </Field>
      </template>
      <Field v-if="addMode === 'cell'" label="报验日期">
        <DateInput :value="addInspection" @change="addInspection = $event" />
      </Field>
    </div>
    <template #footer>
      <t-space>
        <t-button variant="outline" @click="addVisible = false">取消</t-button>
        <t-button theme="primary" @click="handleAddSave">保存</t-button>
      </t-space>
    </template>
  </t-dialog>
</template>