<script setup lang="ts">
import { computed } from 'vue';
import { useRoute } from 'vue-router';

import ProjectNav from '../components/ProjectNav.vue';
import { useNavActionsStore } from '../stores/navActions';
import MainLayout from './MainLayout.vue';

/**
 * 页面骨架：全局顶栏 + 左侧导航 + 右侧内容。
 *
 * 工作台 / 小工具 / 试块记录 / 送检管理 / 设置五页共用同一条路由父级，
 * 页面组件只写自己的内容，不再各自重复 MainLayout + ProjectNav + t-content。
 *
 * 侧栏的「单位管理 / 新建分部 / 分部管理」只在工作台显示（route.meta.navActions），
 * 点击后通过 navActions store 通知工作台打开对应弹窗。
 */
const route = useRoute();
const navActions = useNavActionsStore();

const showActions = computed(() => route.meta.navActions === true);
</script>

<template>
  <MainLayout>
    <t-layout class="workbench__body" direction="horizontal">
      <ProjectNav
        :show-actions="showActions"
        @manage-unit="navActions.request('manage-unit')"
        @create-division="navActions.request('create-division')"
        @manage-division="navActions.request('manage-division')"
      />

      <t-content class="workbench__main">
        <router-view />
      </t-content>
    </t-layout>
  </MainLayout>
</template>
