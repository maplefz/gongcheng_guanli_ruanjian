<template>
  <t-dialog :visible="visible" header="项目档案卡" :width="640" @close="emit('close')">
    <div v-if="loading && !project" class="batch-grid__empty">加载中…</div>
    <template v-else>
      <div class="dialog-rows">
        <Field label="工程名称">
          <t-input v-model="engineeringName" />
        </Field>
        <Field label="项目合同编号">
          <t-input v-model="dealNo" />
        </Field>
        <Field label="开工日期">
          <DateInput :value="startDate" @change="startDate = $event" />
        </Field>
        <Field label="建设单位">
          <t-input v-model="unitConstruction" />
        </Field>
        <Field label="勘察单位">
          <t-input v-model="unitSurvey" />
        </Field>
        <Field label="设计单位">
          <t-input v-model="unitDesign" />
        </Field>
        <Field label="监理单位">
          <t-input v-model="unitSupervision" />
        </Field>
        <Field label="监理简称">
          <t-input v-model="supervisionShort" placeholder="如：监理" />
        </Field>
        <Field label="施工单位">
          <t-input v-model="unitBuilder" />
        </Field>
        <Field label="施工简称">
          <t-input v-model="contractorShort" placeholder="如：承包" />
        </Field>
        <Field label="项目部">
          <t-textarea
            v-model="projectDept"
            :autosize="{ minRows: 2, maxRows: 6 }"
            placeholder="多行填写，换行会原样带入生成资料"
          />
        </Field>
        <Field label="监理部">
          <t-textarea
            v-model="supervisionDept"
            :autosize="{ minRows: 2, maxRows: 6 }"
            placeholder="多行填写，换行会原样带入生成资料"
          />
        </Field>

        <div class="project-dept__summary">
          <span>项目部：{{ projectDeptFlat }}</span>
          <span>监理部：{{ supervisionDeptFlat }}</span>
        </div>

        <div v-for="row in customRows" :key="row.key" class="dialog-row">
          <t-input
            v-model="row.attr_key"
            style="width: 160px; flex: none"
            placeholder="字段名"
          />
          <t-input v-model="row.attr_value" class="dialog-row__control" placeholder="内容" />
          <t-popconfirm content="删除该自定义字段？" @confirm="removeCustomRow(row.key)">
            <t-button variant="text" theme="danger">删除</t-button>
          </t-popconfirm>
        </div>
      </div>

      <div style="margin-top: 10px">
        <t-button variant="outline" :disabled="!project" @click="addCustomRow">
          添加自定义字段
        </t-button>
      </div>
    </template>

    <template #footer>
      <t-space>
        <t-button variant="outline" @click="emit('close')">取消</t-button>
        <t-popconfirm
          theme="danger"
          :content="`将永久删除项目【${project?.name ?? ''}】及其所有关联数据（单位/分部/单元/工序）。`"
          @confirm="handleDelete"
        >
          <t-button theme="danger" variant="outline" :disabled="!project">删除此项目</t-button>
        </t-popconfirm>
        <t-button theme="primary" :loading="saving" @click="handleSave">保存项目信息</t-button>
      </t-space>
    </template>
  </t-dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { MessagePlugin } from 'tdesign-vue-next';

import {
  deleteProject,
  getProject,
  replaceProjectAttributes,
  updateProject,
} from '../api/projects';
import { useApi } from '../composables/useApi';
import type { Project } from '../types';
import DateInput from './DateInput.vue';
import Field from './Field.vue';

const props = defineProps<{ visible: boolean; projectId: number | null }>();
const emit = defineEmits<{ close: []; saved: []; deleted: [] }>();

interface CustomRow {
  key: string;
  attr_key: string;
  attr_value: string;
}

/** 项目档案卡：基础五方主体 + 开工日期 + 自定义字段，整体替换保存。 */
const projectState = useApi<Project | null>(
  // 仅在「打开且已选项目」时请求：关闭弹窗不该再打一次接口
  () => (props.visible && props.projectId ? getProject(props.projectId) : Promise.resolve(null)),
  null,
  () => [props.visible, props.projectId],
);
const project = computed(() => projectState.data.value);
const loading = computed(() => projectState.loading.value);

const engineeringName = ref('');
const startDate = ref<string | null>(null);
const unitConstruction = ref('');
const unitSurvey = ref('');
const unitDesign = ref('');
const unitSupervision = ref('');
const unitBuilder = ref('');
const dealNo = ref('');
const contractorShort = ref('');
const supervisionShort = ref('');
const projectDept = ref('');
const supervisionDept = ref('');
const customRows = ref<CustomRow[]>([]);
const saving = ref(false);

/** 这些固定字段在档案卡上有专属输入框，不走「自定义字段」行 */
const FIXED_ATTR_KEYS = ['项目部', '监理部', '施工简称', '监理简称', '项目合同编号'];

/** 去掉换行符后拼成单行的完整全称，仅用于档案卡上的核对展示 */
const projectDeptFlat = computed(() => projectDept.value.replace(/[\r\n]/g, ''));
const supervisionDeptFlat = computed(() => supervisionDept.value.replace(/[\r\n]/g, ''));

let customSeed = 0;

watch(
  project,
  (value) => {
    if (!value) return;
    engineeringName.value = value.engineering_name ?? '';
    startDate.value = value.start_date ?? null;
    unitConstruction.value = value.unit_construction ?? '';
    unitSurvey.value = value.unit_survey ?? '';
    unitDesign.value = value.unit_design ?? '';
    unitSupervision.value = value.unit_supervision ?? '';
    unitBuilder.value = value.unit_builder ?? '';
    dealNo.value =
      value.attributes.find((attr) => attr.attr_key === '项目合同编号')?.attr_value ?? '';
    contractorShort.value =
      value.attributes.find((attr) => attr.attr_key === '施工简称')?.attr_value ?? '';
    supervisionShort.value =
      value.attributes.find((attr) => attr.attr_key === '监理简称')?.attr_value ?? '';
    projectDept.value = value.attributes.find((attr) => attr.attr_key === '项目部')?.attr_value ?? '';
    supervisionDept.value =
      value.attributes.find((attr) => attr.attr_key === '监理部')?.attr_value ?? '';
    customRows.value = value.attributes
      .filter((attr) => !FIXED_ATTR_KEYS.includes(attr.attr_key))
      .map((attr) => ({
        key: `attr-${attr.id}`,
        attr_key: attr.attr_key,
        attr_value: attr.attr_value ?? '',
      }));
  },
  { immediate: true },
);

const addCustomRow = () => {
  customSeed += 1;
  customRows.value = [
    ...customRows.value,
    { key: `new-${customSeed}`, attr_key: '', attr_value: '' },
  ];
};

const removeCustomRow = (key: string) => {
  customRows.value = customRows.value.filter((row) => row.key !== key);
};

const handleSave = async () => {
  const id = props.projectId;
  if (!id) return;
  saving.value = true;
  try {
    let finalStartDate = startDate.value;
    const attributes: { attr_key: string; attr_value: string }[] = [];
    for (const row of customRows.value) {
      const key = row.attr_key.trim();
      if (!key) continue;
      // 自定义行若命名为「开工日期」，仍映射到真实列，避免重复
      if (key === '开工日期') {
        finalStartDate = row.attr_value || null;
        continue;
      }
      // 固定字段由上方专属输入框负责，忽略同名的自定义行，避免重复
      if (FIXED_ATTR_KEYS.includes(key)) continue;
      if (!row.attr_value) continue;
      attributes.push({ attr_key: key, attr_value: row.attr_value });
    }
    // 项目合同编号：普通单行文本
    if (dealNo.value) {
      attributes.push({ attr_key: '项目合同编号', attr_value: dealNo.value });
    }
    // 施工简称 / 监理简称：普通单行文本
    if (contractorShort.value) {
      attributes.push({ attr_key: '施工简称', attr_value: contractorShort.value });
    }
    if (supervisionShort.value) {
      attributes.push({ attr_key: '监理简称', attr_value: supervisionShort.value });
    }
    // 项目部 / 监理部：换行符原样入库，生成资料时整体替换占位符
    if (projectDept.value) {
      attributes.push({ attr_key: '项目部', attr_value: projectDept.value });
    }
    if (supervisionDept.value) {
      attributes.push({ attr_key: '监理部', attr_value: supervisionDept.value });
    }

    await updateProject(id, {
      engineering_name: engineeringName.value,
      unit_construction: unitConstruction.value,
      unit_survey: unitSurvey.value,
      unit_design: unitDesign.value,
      unit_supervision: unitSupervision.value,
      unit_builder: unitBuilder.value,
      start_date: finalStartDate || null,
    });
    await replaceProjectAttributes(id, attributes);

    MessagePlugin.success('项目信息已保存');
    emit('saved');
    emit('close');
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  } finally {
    saving.value = false;
  }
};

const handleDelete = async () => {
  const id = props.projectId;
  if (!id) return;
  try {
    await deleteProject(id);
    MessagePlugin.success('项目已删除');
    emit('deleted');
    emit('close');
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  }
};
</script>
