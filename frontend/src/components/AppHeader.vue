<template>
  <div class="app-header__left">
    <!-- 顶栏三页完全一致，不显示页面名 / 返回入口，避免页头不一致 -->
    <span class="app-header__project">
      <CityIcon />
      {{ project?.name ?? '未选择项目' }}
    </span>
    <span class="app-header__engineering">{{ project?.engineering_name ?? '' }}</span>
    <t-button variant="outline" :disabled="!effectiveProjectId" @click="infoVisible = true">
      <template #icon><File1Icon /></template>
      项目信息
    </t-button>
    <!-- 默认项目：选中 = 软件启动时自动打开该项目；再次点击取消 -->
    <t-tag
      class="default-project-tag"
      :class="{ 'is-disabled': !effectiveProjectId }"
      :theme="isDefaultProject ? 'primary' : 'default'"
      :variant="isDefaultProject ? 'light' : 'light-outline'"
      :title="defaultTagTitle"
      @click="handleToggleDefault"
    >
      <template #icon><StarIcon /></template>
      默认项目
    </t-tag>
  </div>

  <div class="app-header__right">
    <p>选择项目：</p>
    <t-select
      v-model="projectSelectValue"
      style="width: 220px"
      placeholder="请选择项目"
      :options="projectOptions"
    />
    <!-- 「管理」为文字下拉菜单：新建 / 重命名 / 删除都收进菜单里 -->
    <t-dropdown trigger="click" :options="manageOptions" @click="handleManageClick">
      <t-button variant="text">管理</t-button>
    </t-dropdown>
  </div>

  <!-- 项目档案卡 -->
  <ProjectInfoDialog
    :visible="infoVisible"
    :project-id="effectiveProjectId"
    @close="infoVisible = false"
    @saved="handleInfoSaved"
    @deleted="handleInfoDeleted"
  />

  <!-- 新建项目 -->
  <t-dialog v-model:visible="newProjectVisible" header="新建项目" :width="480">
    <div class="dialog-rows" style="max-height: none">
      <Field label="项目简称">
        <t-input v-model="newProjectName" placeholder="右上角显示的短名称" />
      </Field>
      <Field label="工程名称">
        <t-input v-model="newProjectFullName" placeholder="完整工程全称" />
      </Field>
    </div>
    <template #footer>
      <t-space>
        <t-button variant="outline" @click="newProjectVisible = false">取消</t-button>
        <t-button theme="primary" @click="handleCreateProject">创建项目</t-button>
      </t-space>
    </template>
  </t-dialog>

  <!-- 重命名项目 -->
  <t-dialog v-model:visible="renameVisible" header="重命名项目" :width="420">
    <Field label="项目简称">
      <t-input v-model="renameValue" placeholder="项目简称" />
    </Field>
    <template #footer>
      <t-space>
        <t-button variant="outline" @click="renameVisible = false">取消</t-button>
        <t-button theme="primary" @click="handleRenameProject">保存</t-button>
      </t-space>
    </template>
  </t-dialog>

  <!-- 删除项目 -->
  <t-dialog v-model:visible="deleteVisible" header="删除项目" :width="420">
    <div>
      将永久删除项目【{{ project?.name ?? '' }}】及其所有关联数据（单位工程 / 分部工程 /
      单元工程 / 工序），且无法恢复。
    </div>
    <template #footer>
      <t-space>
        <t-button variant="outline" @click="deleteVisible = false">取消</t-button>
        <t-button theme="danger" @click="handleDeleteProject">确认删除</t-button>
      </t-space>
    </template>
  </t-dialog>

  <!-- 导入项目划分 -->
  <t-dialog v-model:visible="importVisible" header="导入项目划分" :width="560">
    <Field label="项目划分表（.xlsx）">
      <div class="import-file">
        <t-button variant="outline" @click="importInputRef?.click()">选择文件</t-button>
        <span class="import-file__name">{{ importFile?.name ?? '未选择文件' }}</span>
        <input
          ref="importInputRef"
          type="file"
          accept=".xlsx"
          hidden
          @change="handleImportFileChange"
        />
      </div>
    </Field>
    <div class="form-hint">
      表格第一行为标题行，不参与识别。按 A 列（单位工程名称及编号）、B 列（分部工程名称及编号）、
      C 列（单元工程名称）、E 列（单元工程编号）读取；合并单元格的名称与编号写在同一个格子里，
      换行前为名称、换行后为编号。
      <br />
      导入到项目【{{ project?.name ?? '' }}】：同名的单位工程 / 分部工程会复用，单元工程按编号更新。
    </div>
    <template #footer>
      <t-space>
        <t-button variant="outline" @click="importVisible = false">取消</t-button>
        <t-button theme="primary" :loading="importing" @click="handleImportDivision">
          开始导入
        </t-button>
      </t-space>
    </template>
  </t-dialog>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import { MessagePlugin } from 'tdesign-vue-next';

import { importDivision } from '../api/projects';
import Field from './Field.vue';
import { icons } from './icons';
import ProjectInfoDialog from './ProjectInfoDialog.vue';
import { useProjectNavigation } from '../composables/useProjectNavigation';
import { useProjectStore } from '../stores/project';

/**
 * 全局顶栏（工作台 / 小工具 / 设置三页共用，由 MainLayout 统一渲染）。
 *
 * 承载「项目级」的全部操作：项目切换、项目档案卡、新建 / 重命名 / 删除 / 导入划分。
 * 这些操作与具体页面无关，所以不放在任何单个页面里。
 *
 * 页面级操作（单位 / 分部 / 单元 / 工序）仍归各自页面。
 */
const CityIcon = icons.city;
const File1Icon = icons.file1;
const StarIcon = icons.star;

const projectStore = useProjectStore();
const {
  effectiveProjectId,
  effectiveUnitId,
  hierarchy,
  goToProject,
} = useProjectNavigation();

const project = computed(() => projectStore.current);

/** 当前项目是否为「默认项目」——取列表里的标记，保证切项目后标签立即跟着变 */
const isDefaultProject = computed(
  () =>
    projectStore.projects.find((item) => item.id === effectiveProjectId.value)?.is_default ===
    true,
);

const defaultTagTitle = computed(() => {
  if (!effectiveProjectId.value) return '请先选择项目';
  return isDefaultProject.value
    ? '软件启动时自动打开当前项目，点击取消默认'
    : '点击将当前项目设为默认，软件启动时自动打开';
});

const settingDefault = ref(false);

/** 点击标签：未选中 → 设为默认；已选中 → 取消默认（全库无默认时启动回到第一个项目）。 */
const handleToggleDefault = async () => {
  const id = effectiveProjectId.value;
  if (!id || settingDefault.value) return;
  settingDefault.value = true;
  const next = !isDefaultProject.value;
  try {
    await projectStore.setDefaultProject(id, next);
    MessagePlugin.success(next ? '已设为默认项目' : '已取消默认项目');
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  } finally {
    settingDefault.value = false;
  }
};

// 项目列表与详情：顶栏是三页共用的，谁先挂载谁加载（store 内已做列表缓存判断）
onMounted(() => {
  if (projectStore.projects.length === 0) projectStore.loadProjects();
});

watch(
  effectiveProjectId,
  (id) => {
    projectStore.loadProject(id);
  },
  { immediate: true },
);

const projectOptions = computed(() =>
  projectStore.projects.map((item) => ({ label: item.name ?? `#${item.id}`, value: item.id })),
);

const projectSelectValue = computed<number | undefined>({
  get: () => effectiveProjectId.value ?? undefined,
  set: (value) => {
    // 单选下拉不会回传对象；undefined / 空串 / 非正整数一律视为「未选择」
    const id = Number(value);
    goToProject(Number.isInteger(id) && id > 0 ? id : null);
  },
});

// ---------- 弹窗状态 ----------
const infoVisible = ref(false);
const newProjectVisible = ref(false);
const newProjectName = ref('');
const newProjectFullName = ref('');
const renameVisible = ref(false);
const renameValue = ref('');
const deleteVisible = ref(false);

// ---------- 项目操作 ----------
const selectNextProjectAfterRemoval = (removedId: number) => {
  const remaining = projectStore.projects.filter((item) => item.id !== removedId);
  goToProject(remaining[0]?.id ?? null, true);
};

const handleCreateProject = async () => {
  const name = newProjectName.value.trim();
  if (!name) {
    MessagePlugin.error('请填写项目简称');
    return;
  }
  try {
    const created = await projectStore.createProject({
      name,
      engineering_name: newProjectFullName.value.trim(),
    });
    MessagePlugin.success('项目已创建');
    newProjectVisible.value = false;
    newProjectName.value = '';
    newProjectFullName.value = '';
    goToProject(created.id);
    projectStore.loadProjects();
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  }
};

const openRenameDialog = () => {
  renameValue.value = project.value?.name ?? '';
  renameVisible.value = true;
};

const handleRenameProject = async () => {
  const id = effectiveProjectId.value;
  const name = renameValue.value.trim();
  if (!id) return;
  if (!name) {
    MessagePlugin.error('项目简称不能为空');
    return;
  }
  try {
    await projectStore.renameProject(id, name);
    MessagePlugin.success('项目已重命名');
    renameVisible.value = false;
    projectStore.loadProjects();
    projectStore.loadProject(id);
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  }
};

const handleDeleteProject = async () => {
  const id = effectiveProjectId.value;
  if (!id) return;
  try {
    await projectStore.removeProject(id);
    MessagePlugin.success('项目已删除');
    deleteVisible.value = false;
    selectNextProjectAfterRemoval(id);
    projectStore.loadProjects();
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  }
};

const handleInfoSaved = () => {
  projectStore.loadProject(effectiveProjectId.value);
};

const handleInfoDeleted = () => {
  const id = effectiveProjectId.value;
  if (id) selectNextProjectAfterRemoval(id);
  projectStore.loadProjects();
};

// ---------- 导入项目划分 ----------
const importVisible = ref(false);
const importFile = ref<File | null>(null);
const importing = ref(false);
const importInputRef = ref<HTMLInputElement | null>(null);

const openImportDialog = () => {
  importFile.value = null;
  importVisible.value = true;
};

/** 只接受 .xlsx：选错文件时清空，避免上传后才报错。 */
const handleImportFileChange = (event: Event) => {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0] ?? null;
  if (file && !/\.xlsx$/i.test(file.name)) {
    MessagePlugin.error('请选择 .xlsx 格式的项目划分表');
    input.value = '';
    importFile.value = null;
    return;
  }
  importFile.value = file;
};

const handleImportDivision = async () => {
  const id = effectiveProjectId.value;
  if (!id) return;
  if (!importFile.value) {
    MessagePlugin.error('请先选择项目划分表文件');
    return;
  }
  importing.value = true;
  try {
    const result = await importDivision(id, importFile.value);
    const updated = result.cell_updated ? `，更新单元工程 ${result.cell_updated} 个` : '';
    MessagePlugin.success(
      `导入完成：新增单位工程 ${result.unit_created} 个、分部工程 ${result.division_created} 个、` +
        `单元工程 ${result.cell_created} 个${updated}`,
    );
    importVisible.value = false;
    importFile.value = null;
    // 侧栏数据直接刷新；单元工程属于页面私有数据，用信号通知页面自行刷新
    hierarchy.loadUnits(id, true);
    hierarchy.loadDivisions(effectiveUnitId.value, true);
    hierarchy.notifyImported();
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  } finally {
    importing.value = false;
  }
};

// ---------- 「管理」菜单 ----------
const manageOptions = computed(() => [
  { content: '新建项目', value: 'create' },
  { content: '重命名', value: 'rename', disabled: !effectiveProjectId.value },
  { content: '导入项目划分', value: 'import', disabled: !effectiveProjectId.value },
  { content: '删除项目', value: 'delete', disabled: !effectiveProjectId.value },
]);

const handleManageClick = (item: { value?: unknown }) => {
  // TDesign 的 DropdownOption.value 允许对象，这里只认字符串动作名
  const action = String(item.value ?? '');
  if (action === 'create') newProjectVisible.value = true;
  if (action === 'rename') openRenameDialog();
  if (action === 'import') openImportDialog();
  if (action === 'delete') deleteVisible.value = true;
};
</script>
