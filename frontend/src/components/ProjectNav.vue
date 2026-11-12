<template>
  <t-aside class="workbench__aside">
    <t-alert
      v-if="projectStore.error"
      theme="error"
      :message="`无法连接后端服务：${projectStore.error}`"
      style="margin-bottom: 12px"
    />

    <div v-if="!effectiveProjectId" class="empty-tip">请在右上角选择或新建项目</div>
    <template v-else>
      <div class="section-title">
        <span class="section-title__text">工程导航</span>
        <t-button v-if="showActions" variant="outline" @click="emit('manage-unit')">
          单位管理
        </t-button>
      </div>

      <div v-if="hierarchy.unitsLoading && units.length === 0" class="batch-grid__empty">
        正在加载单位工程…
      </div>
      <div v-else-if="units.length === 0" class="batch-grid__empty">
        暂无单位工程<template v-if="showActions">，点击「单位管理」添加</template>
      </div>

      <!-- 一级＝单位工程（可展开），二级＝该单位下的分部工程；同级只展开一个 -->
      <t-menu
        class="app-menu"
        theme="light"
        width="100%"
        expand-mutex
        :value="menuActiveValue"
        :expanded="expandedUnits"
        @change="handleMenuChange"
        @expand="handleMenuExpand"
      >
        <t-submenu v-for="unit in units" :key="unit.id" :value="unitMenuValue(unit.id)">
          <template #title>
            <EllipsisLabel :text="unitTitle(unit)" />
          </template>
          <template v-if="unit.id === effectiveUnitId">
            <t-menu-item
              v-for="division in divisions"
              :key="division.id"
              :value="divisionMenuValue(division.id)"
            >
              <EllipsisLabel :text="divisionTitle(division)" tooltip />
            </t-menu-item>
          </template>
        </t-submenu>

        <!-- 「小工具 / 施工日志 / 送检管理 / 试块记录 / 设置」与单位工程同列，排在下方 -->
        <t-menu-item :value="TOOLS_MENU_VALUE">
          <span class="menu-tools">
            <ToolsIcon />
            <EllipsisLabel text="小工具" />
          </span>
        </t-menu-item>
        <t-menu-item :value="CONSTRUCTION_LOGS_MENU_VALUE">
          <span class="menu-tools">
            <CatalogIcon />
            <EllipsisLabel text="施工日志" />
          </span>
        </t-menu-item>
        <t-menu-item :value="INSPECTIONS_MENU_VALUE">
          <span class="menu-tools">
            <BulletpointIcon />
            <EllipsisLabel text="送检管理" />
          </span>
        </t-menu-item>
        <t-menu-item :value="TESTBLOCKS_MENU_VALUE">
          <span class="menu-tools">
            <ControlPlatformIcon />
            <EllipsisLabel text="试块记录" />
          </span>
        </t-menu-item>
        <t-menu-item :value="SETTINGS_MENU_VALUE">
          <span class="menu-tools">
            <SettingIcon />
            <EllipsisLabel text="设置" />
          </span>
        </t-menu-item>
      </t-menu>

      <div v-if="showActions && effectiveUnitId" class="aside-toolbar">
        <t-button variant="outline" @click="emit('create-division')">新建分部工程</t-button>
        <t-button variant="outline" @click="emit('manage-division')">分部管理</t-button>
      </div>
    </template>
  </t-aside>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue';

import EllipsisLabel from './EllipsisLabel.vue';
import { icons } from './icons';
import { useProjectNavigation } from '../composables/useProjectNavigation';
import { useProjectStore } from '../stores/project';
import type { Division, Unit } from '../types';

/**
 * 全局侧栏导航（工作台 / 小工具 / 施工日志 / 送检管理 / 试块记录 / 设置共用）。
 *
 * 数据来自 hierarchy store（单位 / 分部），选中态来自 URL：
 * - 在工作台：点单位/分部切换层级；
 * - 在工具页：仍能看到并展开上次的单位与分部，点击后跳回工作台对应层级。
 *
 * showActions=false 时隐藏「单位管理 / 新建分部 / 分部管理」——
 * 这些操作要在工作台里打开对应弹窗，工具页只做导航。
 */
const props = withDefaults(defineProps<{ showActions?: boolean }>(), { showActions: true });

const emit = defineEmits<{
  'manage-unit': [];
  'create-division': [];
  'manage-division': [];
}>();

const ToolsIcon = icons.tools;
const CatalogIcon = icons.catalog;
const ControlPlatformIcon = icons.controlPlatform;
const BulletpointIcon = icons.bulletpoint;
const SettingIcon = icons.setting;

/** 菜单值前缀：单位工程与分部工程是两张表，id 可能相同，加前缀避免互相串高亮。 */
const UNIT_VALUE_PREFIX = 'unit:';
const DIVISION_VALUE_PREFIX = 'division:';
const TOOLS_MENU_VALUE = 'tools';
const CONSTRUCTION_LOGS_MENU_VALUE = 'construction-logs';
const INSPECTIONS_MENU_VALUE = 'inspections';
const TESTBLOCKS_MENU_VALUE = 'testblocks';
const SETTINGS_MENU_VALUE = 'settings';

const unitMenuValue = (id: number) => `${UNIT_VALUE_PREFIX}${id}`;
const divisionMenuValue = (id: number) => `${DIVISION_VALUE_PREFIX}${id}`;
const unitTitle = (unit: Unit) => unit.name || `#${unit.id}`;
const divisionTitle = (division: Division) => division.name || `#${division.id}`;

const projectStore = useProjectStore();
const {
  unitId,
  divisionId,
  effectiveProjectId,
  effectiveUnitId,
  isToolsPage,
  isConstructionLogsPage,
  isTestBlocksPage,
  isInspectionsPage,
  isSettingsPage,
  hierarchy,
  goToUnit,
  goToDivision,
  goToTools,
  goToConstructionLogs,
  goToTestBlocks,
  goToInspections,
  goToSettings,
} = useProjectNavigation();

const units = computed(() => hierarchy.units);
const divisions = computed(() => hierarchy.divisions);

/**
 * 展开态：由我们持有（受控）。
 * 用 effectiveUnitId 而非 URL 的 unitId —— 工具页没有 u 段，也要展开上次的单位。
 */
const expandedUnits = ref<string[]>(
  effectiveUnitId.value === null ? [] : [unitMenuValue(effectiveUnitId.value)],
);

watch(effectiveUnitId, (id) => {
  expandedUnits.value = id === null ? [] : [unitMenuValue(id)];
});

/** 高亮：工具页/施工日志/送检管理/试块记录/设置高亮各自菜单项；工作台按 URL 高亮分部或单位。 */
const menuActiveValue = computed(() => {
  if (isToolsPage.value) return TOOLS_MENU_VALUE;
  if (isConstructionLogsPage.value) return CONSTRUCTION_LOGS_MENU_VALUE;
  if (isInspectionsPage.value) return INSPECTIONS_MENU_VALUE;
  if (isTestBlocksPage.value) return TESTBLOCKS_MENU_VALUE;
  if (isSettingsPage.value) return SETTINGS_MENU_VALUE;
  if (divisionId.value !== null) return divisionMenuValue(divisionId.value);
  if (unitId.value !== null) return unitMenuValue(unitId.value);
  return undefined;
});

/**
 * 点一级菜单＝切换单位工程（TDesign 的 SubMenu 在 expandMutex 下只触发 expand，不触发 change）。
 * TDesign 各版本的 expand 回调可能是数组也可能是单值，这里统一归一，避免换版本后 TypeError。
 */
const handleMenuExpand = (values: unknown) => {
  const raw = Array.isArray(values) ? values : [values];
  const next = raw
    .filter((value) => value !== undefined && value !== null)
    .map((value) => String(value))
    .filter((value) => value.startsWith(UNIT_VALUE_PREFIX));
  const prev = expandedUnits.value;
  const added = next.find((value) => !prev.includes(value));
  if (added) {
    // 新展开：同级只保留这一个（expandMutex 收不起没有子节点的空单位，这里兜底）
    expandedUnits.value = [added];
    goToUnit(Number(added.slice(UNIT_VALUE_PREFIX.length)));
    return;
  }
  // 收起：采纳菜单给出的新集合
  expandedUnits.value = next;
};

const handleMenuChange = (value: string | number) => {
  const raw = String(value);
  if (raw === TOOLS_MENU_VALUE) {
    goToTools();
    return;
  }
  if (raw === CONSTRUCTION_LOGS_MENU_VALUE) {
    goToConstructionLogs();
    return;
  }
  if (raw === TESTBLOCKS_MENU_VALUE) {
    goToTestBlocks();
    return;
  }
  if (raw === INSPECTIONS_MENU_VALUE) {
    goToInspections();
    return;
  }
  if (raw === SETTINGS_MENU_VALUE) {
    goToSettings();
    return;
  }
  if (raw.startsWith(DIVISION_VALUE_PREFIX)) {
    goToDivision(Number(raw.slice(DIVISION_VALUE_PREFIX.length)));
  }
};
</script>
