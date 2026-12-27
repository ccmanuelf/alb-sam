<script setup lang="ts">
import type { BarSeriesOption } from 'echarts/charts'
import type { GridComponentOption, LegendComponentOption, MarkAreaComponentOption, MarkLineComponentOption, TooltipComponentOption } from 'echarts/components'
import type { ComposeOption, ECharts } from 'echarts/core'
import { BarChart } from 'echarts/charts'
import { GridComponent, LegendComponent, MarkAreaComponent, MarkLineComponent, TooltipComponent } from 'echarts/components'
import { init, use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { axisTop } from '@/lib/axis'
import { layerAt } from '@/lib/stack'

// ECharts is the chart library for every interactive chart (design-system rules.md, rule 7). Only the parts this
// chart uses are registered, so the build carries no other chart type.
use([BarChart, GridComponent, LegendComponent, MarkAreaComponent, MarkLineComponent, TooltipComponent, CanvasRenderer])

type Option = ComposeOption<BarSeriesOption | GridComponentOption | LegendComponentOption | MarkAreaComponentOption | MarkLineComponentOption | TooltipComponentOption>

interface Series {
  label: string
  /** null leaves the column empty, as a stacked layer does where a station has fewer steps. */
  data: (number | null)[]
  role: 'main' | 'comparison'
  /** In a stacked chart, the name each segment shows in its tooltip, column by column. */
  names?: (string | null)[]
  /** In a stacked chart, each segment's value as the page writes it (its own digits and decimal mark), for its tooltip. */
  texts?: (string | null)[]
}

/** A level across the whole plot, labelled at its right end: solid in ink, dashed in a quieter gray. */
interface Line {
  label: string
  value: number
  style: 'solid' | 'dashed'
  /** Where the label sits: above the line, or under it. */
  labelSide: 'above' | 'below'
}

/** A shaded band across the plot between two levels, labelled inside it. */
interface Band {
  from: number
  to: number
  label: string
}

const props = withDefaults(defineProps<{
  labels: string[]
  series: Series[]
  ariaLabel: string
  selectedIndex?: number | null
  badIndexes?: number[]
  axisLabel?: string
  lines?: Line[]
  band?: Band | null
  /** Every series stacked on the others, one bar per column made of its segments (a station and its steps). */
  stacked?: boolean
  /** In a stacked chart, the one segment drawn selected: its column, and its layer (the series it belongs to). */
  selectedSegment?: { column: number, layer: number } | null
}>(), {
  selectedIndex: null,
  selectedSegment: null,
  badIndexes: () => [],
  axisLabel: '',
  lines: () => [],
  band: null,
  stacked: false,
})

// The column clicked, and in a stacked chart the layer of the segment under the click (null where there is none).
const emit = defineEmits<{ pick: [index: number, layer: number | null] }>()

const container = ref<HTMLDivElement>()
let chart: ECharts | undefined
let themeObserver: MutationObserver | undefined
let resizeObserver: ResizeObserver | undefined

// ECharts draws on a canvas, so colors are read from the tokens each time it draws.
function token(name: string) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

function buildOption(): Option {
  const family = getComputedStyle(document.body).fontFamily
  const text = { color: token('--subtle-foreground'), fontFamily: family, fontSize: 12 }
  // A stacked chart's series are layers, not things to name: what each segment is shows in its tooltip.
  const withLegend = props.series.length > 1 && !props.stacked
  // Lines and a band need the value axis to reach them: ECharts sizes it from the bars alone, so with no bars it would
  // not draw them at all. From 0, to a whole step above the highest level or bar.
  const levels = [...props.lines.map(line => line.value), ...(props.band ? [props.band.from, props.band.to] : [])]
  const marked = levels.length > 0
  // The bars' heights: each value, or in a stacked chart each column's total.
  const heights = props.stacked
    ? props.labels.map((_, index) => props.series.reduce((total, series) => total + (series.data[index] ?? 0), 0))
    : props.series.flatMap(series => series.data.filter((value): value is number => value !== null))

  // Rule 7: neutral by default, destructive for a bad status, cobalt for the selected bar or segment.
  function mainColor(index: number, layer: number) {
    if (props.selectedSegment && props.selectedSegment.column === index && props.selectedSegment.layer === layer)
      return token('--primary')
    if (index === props.selectedIndex)
      return token('--primary')
    if (props.badIndexes.includes(index))
      return token('--destructive')
    return token('--chart-1')
  }

  return {
    animation: false,
    textStyle: { fontFamily: family },
    // The axis labels and the axis name stay inside the canvas.
    grid: {
      left: 8,
      right: 8,
      top: withLegend ? 40 : 12,
      bottom: 4,
      outerBoundsMode: 'same',
      outerBoundsContain: 'all',
    },
    legend: {
      show: withLegend,
      top: 0,
      left: 0,
      icon: 'rect',
      itemWidth: 12,
      itemHeight: 12,
      // A click on a legend entry would hide its series, which would break the link with the grid (rule 7).
      selectedMode: false,
      data: props.series.map(series => series.label),
      textStyle: { color: token('--muted-foreground'), fontFamily: family, fontSize: 12 },
    },
    tooltip: {
      trigger: props.stacked ? 'item' : 'axis',
      ...(props.stacked ? { formatter: (item: unknown) => segmentTip(item) } : {}),
      axisPointer: { type: 'none' },
      // Drawn on the canvas with the rest of the chart, so it takes its colors from the same tokens.
      renderMode: 'richText',
      backgroundColor: token('--foreground'),
      // In this mode ECharts always draws a 1px border, in its own gray unless given one, and a shadow by default;
      // neither has a token, so the border takes the panel's color and the shadow is off.
      borderColor: token('--foreground'),
      borderRadius: 6,
      shadowBlur: 0,
      shadowOffsetX: 0,
      shadowOffsetY: 0,
      shadowColor: 'transparent',
      padding: [6, 8],
      // One weight for names and values: ECharts draws values at 900, and Source Sans 3 is loaded at 400 to 700 only.
      textStyle: { color: token('--card'), fontFamily: family, fontSize: 12, fontWeight: 400 },
    },
    xAxis: {
      type: 'category',
      // A copy: the app's labels can be reactive, and ECharts keeps what it is given. The series build new arrays.
      data: [...props.labels],
      axisLine: { lineStyle: { color: token('--border') } },
      axisTick: { show: false },
      // Every bar keeps its name while the names fit. ECharts' own spacing drops names that would still fit at
      // phone width; only names that really overlap are hidden.
      axisLabel: { ...text, interval: 0, hideOverlap: true },
      splitLine: { show: false },
    },
    yAxis: {
      type: 'value',
      name: props.axisLabel,
      nameLocation: 'middle',
      nameRotate: 90,
      nameGap: 40,
      nameTextStyle: text,
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: text,
      splitLine: { lineStyle: { color: token('--chart-grid') } },
      ...(marked ? { min: 0, max: axisTop([...levels, ...heights]) } : {}),
    },
    series: [...props.series.map((series, layer): BarSeriesOption => {
      const main = series.role === 'main'
      return {
        type: 'bar',
        name: series.label,
        data: series.data.map((value, index) => (main
          ? { value: value ?? '-', name: series.names?.[index] ?? undefined, text: series.texts?.[index] ?? undefined, itemStyle: { color: mainColor(index, layer) } }
          : value ?? '-')),
        ...(props.stacked ? { stack: 'columns' } : {}),
        itemStyle: {
          // The series color is the one the legend shows, so the legend stays neutral whatever bar is selected.
          color: token(main ? '--chart-1' : '--chart-2'),
          // --chart-2 alone is too faint against a card, so comparison bars carry an outline. ECharts places bars at
          // fractional pixels and centers the stroke on the edge, so a 1px outline is blended across two pixels and
          // falls under 3:1; at 2px, at least one whole pixel is drawn in full.
          // Stacked segments are parted by a 2px line in the card's color, so two steps of one color stay two.
          borderColor: token(props.stacked ? '--card' : '--muted-foreground'),
          borderWidth: props.stacked ? 2 : main ? 0 : 2,
          borderRadius: props.stacked ? 0 : [4, 4, 0, 0],
        },
        // Left on, hover would lighten the bar, a color no token defines.
        emphasis: { disabled: true },
        barCategoryGap: '30%',
        barGap: '11%',
      }
    }), ...(marked ? [marks(text)] : [])],
  }
}

// A stacked segment's tooltip: the segment's own name and its value, as the page writes it where it was given.
function segmentTip(item: unknown): string {
  const { data, value } = (item ?? {}) as { data?: { name?: string, text?: string }, value?: unknown }
  const shown = data?.text ?? String(value ?? '')
  return data?.name ? `${data.name}: ${shown}` : shown
}

// The lines and the band ride on a series of their own with no bars, so they never depend on the bars there are.
function marks(text: { color: string, fontFamily: string, fontSize: number }): BarSeriesOption {
  return {
    type: 'bar',
    name: '',
    data: [],
    silent: true,
    markLine: {
      silent: true,
      symbol: 'none',
      animation: false,
      data: props.lines.map(line => ({
        yAxis: line.value,
        name: line.label,
        lineStyle: { color: token(line.style === 'solid' ? '--foreground' : '--muted-foreground'), type: line.style, width: 2 },
        label: { formatter: line.label, position: line.labelSide === 'above' ? 'insideEndTop' : 'insideEndBottom', ...text, color: token('--foreground') },
      })),
    },
    ...(props.band
      ? {
          markArea: {
            silent: true,
            animation: false,
            itemStyle: { color: token('--chart-2'), opacity: 0.6 },
            label: { formatter: props.band.label, position: 'inside', ...text, color: token('--foreground') },
            data: [[{ yAxis: props.band.from }, { yAxis: props.band.to }]],
          },
        }
      : {}),
  }
}

// The column under a point inside the plot, and the value at that height, or null outside it. A click anywhere in a
// column selects its row, not only a click on the bar itself.
function pointAt(x: number, y: number): { column: number, value: number } | null {
  if (!chart || !chart.containPixel({ gridIndex: 0 }, [x, y]))
    return null
  const [column, value] = chart.convertFromPixel({ gridIndex: 0 }, [x, y]) as number[]
  const index = Math.round(column ?? Number.NaN)
  return Number.isInteger(index) && index >= 0 && index < props.labels.length ? { column: index, value: value ?? Number.NaN } : null
}

function columnAt(x: number, y: number): number | null {
  return pointAt(x, y)?.column ?? null
}

function draw() {
  if (!container.value)
    return
  if (!chart) {
    chart = init(container.value, undefined, { renderer: 'canvas' })
    const zr = chart.getZr()
    zr.on('click', (event) => {
      const point = pointAt(event.offsetX, event.offsetY)
      if (point !== null)
        emit('pick', point.column, props.stacked ? layerAt(props.series, point.column, point.value) : null)
    })
    // The pointer marks where a click selects a row: the whole plot.
    zr.on('mousemove', (event) => {
      zr.setCursorStyle(columnAt(event.offsetX, event.offsetY) === null ? 'default' : 'pointer')
    })
    // The test build only (VITE_TEST_HOOKS=1, which playwright.config.ts sets for its build): where the chart draws a
    // column and a value, so a browser test can click a segment. A canvas has no element per bar to click, and this
    // reads the chart's own geometry rather than guessing it. A normal build carries none of it.
    if (import.meta.env.VITE_TEST_HOOKS === '1') {
      Object.assign(container.value, {
        chartPixel: (column: number, value: number) => chart?.convertToPixel({ gridIndex: 0 }, [column, value]),
      })
    }
  }
  chart.setOption(buildOption(), { notMerge: true })
}

onMounted(() => {
  draw()
  // The fonts load after the first paint, and the canvas keeps whatever font it drew with.
  document.fonts?.ready.then(draw)
  themeObserver = new MutationObserver(draw)
  themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] })
  // The card changes width with the window, and the canvas is drawn at a fixed size until told otherwise.
  if (typeof ResizeObserver !== 'undefined' && container.value) {
    resizeObserver = new ResizeObserver(() => chart?.resize())
    resizeObserver.observe(container.value)
  }
})

onBeforeUnmount(() => {
  themeObserver?.disconnect()
  resizeObserver?.disconnect()
  chart?.dispose()
})

// Deep, so a series changed in place redraws too, not only a new array.
watch(() => [props.labels, props.series, props.selectedIndex, props.selectedSegment, props.badIndexes, props.axisLabel, props.lines, props.band, props.stacked], draw, { deep: true })
</script>

<template>
  <div ref="container" class="h-72 w-full" role="img" :aria-label="ariaLabel" />
</template>
