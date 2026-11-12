<template>
  <div>
    <div style="display: grid; grid-template-columns: 2fr 1.2fr 1.2fr; gap: 12px">
      <Field label="部位">
        <t-input v-model="locationDetail" placeholder="必填" />
      </Field>
      <Field label="报验单号">
        <t-input v-model="inspectionCode" />
      </Field>
      <Field label="施工日期">
        <DateInput :value="processDate" @change="processDate = $event" />
      </Field>
    </div>

    <div class="process-form__row">
      <t-radio :checked="isConcrete" allow-uncheck @click="toggleConcrete">混凝土</t-radio>
      <t-select
        v-model="concreteGrade"
        label="浇筑标号："
        :options="gradeOptions"
        :disabled="!isConcrete"
        placeholder="请选择标号"
        style="width: 190px"
      />
      <t-input-adornment prepend="浇筑部位">
        <t-input
          v-model="concreteLocation"
          :disabled="!isConcrete"
          placeholder="请输入浇筑部位"
          style="width: 200px"
        />
      </t-input-adornment>
      <!-- label 传数组：第 1 项为开启文案，第 2 项为关闭文案 
      <!-- 保留开关备用
      <t-switch v-model="isCompleted" :label="['资料已完成', '资料未完成']" /> -->
      <t-radio v-model="isCompleted" allow-uncheck >资料已完成</t-radio>
      <!-- 生成入口放在「资料完成」右侧，选中部位后才显示 -->
      <t-button v-if="selected" theme="primary" @click="docGenVisible = true">
        生成工序资料
      </t-button>
    </div>

    <Field label="备注" style="margin-top: 12px">
      <t-textarea
        v-model="remarks"
        placeholder="可留空；勾选「混凝土」并填写日期后，保存时会自动追加龄期信息"
        :autosize="{ minRows: 2, maxRows: 6 }"
      />
    </Field>

    <div class="form-hint">
      勾选「混凝土」并填写日期后，保存时备注会自动追加「浇筑：日期；28天：日期」信息。
    </div>

    <div class="process-form__actions">
      <template v-if="selected">
        <t-button theme="primary" :loading="saving" @click="handleSave">保存部位</t-button>
        <t-popconfirm theme="danger" content="确认删除该工序？" @confirm="handleDelete">
          <t-button variant="outline" theme="danger">删除部位</t-button>
        </t-popconfirm>
      </template>
      <t-button v-else theme="primary" :loading="saving" @click="handleSave">添加新部位</t-button>
    </div>

    <DocGenDialog
      :visible="docGenVisible"
      :cell-id="cellId"
      :location-detail="locationDetail"
      @close="docGenVisible = false"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue';
import { MessagePlugin } from 'tdesign-vue-next';

import { createProcess, deleteProcess, updateProcess } from '../api/hierarchy';
import type { ProcessItem } from '../types';
import DateInput from './DateInput.vue';
import DocGenDialog from './DocGenDialog.vue';
import Field from './Field.vue';

/** 工序录入/编辑表单。混凝土 28 天龄期由后端在保存时自动追加到备注。 */
const props = defineProps<{ cellId: number; selected: ProcessItem | null }>();
const emit = defineEmits<{ saved: [] }>();

const locationDetail = ref('');
const inspectionCode = ref('');
const processDate = ref<string | null>(null);
const isConcrete = ref(false);
const concreteGrade = ref('');
const concreteLocation = ref('');
const isCompleted = ref(false);
const remarks = ref('');
const saving = ref(false);
const docGenVisible = ref(false);

/** 浇筑标号可选项（土建常用强度等级，默认 C30） */
const GRADE_OPTIONS = ['C15', 'C20', 'C25', 'C30', 'C35'];
const DEFAULT_GRADE = 'C30';
const gradeOptions = GRADE_OPTIONS.map((value) => ({ label: value, value }));

/** 单选按钮本身不维护状态，这里手动切换；勾选时补一个默认标号。 */
const toggleConcrete = () => {
  isConcrete.value = !isConcrete.value;
  if (isConcrete.value && !concreteGrade.value) concreteGrade.value = DEFAULT_GRADE;
};

// 切换选中工序 / 切换单元工程时把表单重置成该工序的内容（未选中即「新增」空表单）。
// immediate：组件挂载时若已有选中项（例如深链恢复后直接落在某条工序上），也要完成首次填充。
watch(
  [() => props.selected, () => props.cellId],
  () => {
    locationDetail.value = props.selected?.location_detail ?? '';
    inspectionCode.value = props.selected?.inspection_code ?? '';
    processDate.value = props.selected?.process_date ?? null;
    isConcrete.value = props.selected?.is_concrete ?? false;
    concreteGrade.value =
      props.selected?.concrete_grade || (props.selected?.is_concrete ? DEFAULT_GRADE : '');
    concreteLocation.value = props.selected?.concrete_location ?? '';
    isCompleted.value = props.selected?.is_completed ?? false;
    remarks.value = props.selected?.remarks ?? '';
  },
  { immediate: true },
);

const handleSave = async () => {
  const location = locationDetail.value.trim();
  if (!location) {
    MessagePlugin.error('请填写部位名称');
    return;
  }
  saving.value = true;
  try {
    const payload = {
      location_detail: location,
      inspection_code: inspectionCode.value,
      process_date: processDate.value,
      is_concrete: isConcrete.value,
      // 未勾选混凝土时不保存标号 / 部位，避免残留脏数据
      concrete_grade: isConcrete.value ? concreteGrade.value || DEFAULT_GRADE : null,
      concrete_location: isConcrete.value ? concreteLocation.value.trim() : null,
      is_completed: isCompleted.value,
      remarks: remarks.value,
    };
    if (props.selected) {
      await updateProcess(props.selected.id, payload);
      MessagePlugin.success('已保存');
    } else {
      await createProcess({ cell_id: props.cellId, ...payload });
      MessagePlugin.success('已添加');
    }
    emit('saved');
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  } finally {
    saving.value = false;
  }
};

const handleDelete = async () => {
  if (!props.selected) return;
  try {
    await deleteProcess(props.selected.id);
    MessagePlugin.success('已删除');
    emit('saved');
  } catch (err) {
    MessagePlugin.error((err as Error).message);
  }
};
</script>
