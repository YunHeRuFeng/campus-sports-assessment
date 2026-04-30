<script setup lang="ts">
import * as echarts from "echarts";
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import type { Metric } from "../types/api";

const props = defineProps<{
  metrics: Metric[];
  activeMetricCode?: string;
}>();

const emit = defineEmits<{
  metricSelected: [metricCode: string];
}>();

const chartEl = ref<HTMLDivElement | null>(null);
let chart: echarts.ECharts | null = null;
let resizeObserver: ResizeObserver | null = null;

const chartMetrics = computed(() =>
  props.metrics.filter((metric) => Array.isArray(metric.series) && metric.series.length > 0)
);
const hasChartData = computed(() => chartMetrics.value.length > 0);

function renderChart(): void {
  if (!chartEl.value) {
    return;
  }
  if (!chart) {
    chart = echarts.init(chartEl.value);
  }

  chart.setOption({
    color: ["#416fa6", "#247a61", "#c98b2c", "#7c5aa6", "#b94a48", "#4f7f8a"],
    grid: { top: 34, left: 44, right: 24, bottom: 34 },
    tooltip: {
      trigger: "axis",
      valueFormatter: (value: number) => `${value}`
    },
    legend: {
      top: 0,
      itemWidth: 12,
      itemHeight: 8,
      textStyle: { color: "#4c565c", fontSize: 12 }
    },
    xAxis: {
      type: "value",
      name: "秒",
      axisLabel: { color: "#667177" },
      splitLine: { lineStyle: { color: "#e7e0d4" } }
    },
    yAxis: {
      type: "value",
      axisLabel: { color: "#667177" },
      splitLine: { lineStyle: { color: "#ece6dc" } }
    },
    series: chartMetrics.value.map((metric) => ({
      id: metric.code,
      name: `${metric.name} (${metric.unit})`,
      type: "line",
      smooth: true,
      symbol: metric.code === props.activeMetricCode ? "circle" : "emptyCircle",
      symbolSize: metric.code === props.activeMetricCode ? 8 : 5,
      lineStyle: {
        width: metric.code === props.activeMetricCode ? 3 : 2
      },
      emphasis: { focus: "series" },
      data: metric.series.map((point) => [Number((point.time_ms / 1000).toFixed(2)), point.value])
    }))
  }, true);

  chart.off("click");
  chart.on("click", (params) => {
    const metric = chartMetrics.value.find((item) => `${item.name} (${item.unit})` === params.seriesName);
    if (metric) {
      emit("metricSelected", metric.code);
    }
  });
}

onMounted(() => {
  renderChart();
  if (chartEl.value) {
    resizeObserver = new ResizeObserver(() => chart?.resize());
    resizeObserver.observe(chartEl.value);
  }
});

watch(() => [props.metrics, props.activeMetricCode], renderChart, { deep: true });

onBeforeUnmount(() => {
  resizeObserver?.disconnect();
  chart?.dispose();
});
</script>

<template>
  <section class="panel metrics-panel">
    <div class="panel-heading compact">
      <div>
        <h2>指标曲线</h2>
        <p>膝角、髋角、躯干、摆臂时序与稳定性</p>
      </div>
    </div>
    <div class="metric-chart-wrap">
      <div ref="chartEl" class="metric-chart" />
      <div v-if="!hasChartData" class="metric-empty-state">
        <strong>暂无可绘制的指标曲线</strong>
        <span>请重新分析视频或检查后端算法输出。</span>
      </div>
    </div>
  </section>
</template>
