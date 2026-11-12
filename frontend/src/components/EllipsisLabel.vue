<template>
  <!-- 单根节点：tooltip=false 时用 disabled 关掉气泡，避免多根 fragment 丢失外部属性 -->
  <t-tooltip
    :content="text"
    :disabled="!tooltip"
    placement="right"
    theme="light"
    show-arrow
  >
    <span class="menu-ellipsis">{{ text }}</span>
  </t-tooltip>
</template>

<script setup lang="ts">
/**
 * 侧边导航里的长名称：宽度不够时省略号。
 * tooltip=true 时悬浮气泡显示完整文字（只有二级导航「分部工程」需要），
 * 气泡统一从右侧弹出、白底黑字。
 */
defineProps<{ text: string; tooltip?: boolean }>();
</script>
