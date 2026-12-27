import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, isReactive, nextTick, ref } from 'vue'
import ChartCanvas from '@/components/shared/ChartCanvas.vue'

// jsdom has no canvas, so ECharts is replaced here and only here. The component, its watch, its event handlers and
// Vue's reactivity are real. What ECharts really draws is checked in the browser tests.
interface Drawn {
  xAxis: { data: string[] }
  yAxis: { min?: number, max?: number }
  legend: { data: string[] }
  series: {
    data: ({ value: number } | number)[]
    markLine?: { data: { yAxis: number, label: { formatter: string, position: string }, lineStyle: { type: string } }[] }
    markArea?: { label: { formatter: string }, data: [{ yAxis: number }, { yAxis: number }][] }
  }[]
}

type Handler = (event: { offsetX: number, offsetY: number }) => void

interface FakeChart {
  option: Drawn
  setOption: ReturnType<typeof vi.fn>
  dispose: ReturnType<typeof vi.fn>
  handlers: Record<string, Handler>
  // The plot spans x 100 to 400 and y 0 to 200; each of three columns is 100 wide.
  containPixel: (finder: unknown, point: number[]) => boolean
  convertFromPixel: (finder: unknown, point: number[]) => number[]
}

const charts = vi.hoisted(() => [] as FakeChart[])

vi.mock('echarts/core', () => ({
  use: () => {},
  init: () => {
    const chart: FakeChart = {
      option: undefined as never,
      setOption: vi.fn((option: Drawn) => {
        chart.option = option
      }),
      dispose: vi.fn(),
      handlers: {},
      containPixel: (_finder, [x, y]) => x! >= 100 && x! <= 400 && y! >= 0 && y! <= 200,
      convertFromPixel: (_finder, [x, y]) => [(x! - 150) / 100, 200 - y!],
    }
    Object.assign(chart, {
      getZr: () => ({
        on: (name: string, handler: Handler) => {
          chart.handlers[name] = handler
        },
        setCursorStyle: () => {},
      }),
      resize: () => {},
    })
    charts.push(chart)
    return chart
  },
}))
vi.mock('echarts/charts', () => ({ BarChart: {} }))
vi.mock('echarts/components', () => ({ GridComponent: {}, LegendComponent: {}, MarkAreaComponent: {}, MarkLineComponent: {}, TooltipComponent: {} }))
vi.mock('echarts/renderers', () => ({ CanvasRenderer: {} }))

const resizeObservers = vi.hoisted(() => [] as { disconnect: ReturnType<typeof vi.fn> }[])
vi.stubGlobal('ResizeObserver', class {
  observe = () => {}
  disconnect = vi.fn()
  constructor() {
    resizeObservers.push(this)
  }
})

afterEach(() => {
  vi.restoreAllMocks()
})

function mountWithSeries() {
  const series = ref([{ label: 'Assigned', data: [1, 2, 3], role: 'main' as const }])
  const labels = ref(['a', 'b', 'c'])
  const picks: number[] = []
  const app = createApp({
    render: () => h(ChartCanvas, {
      labels: labels.value,
      series: series.value,
      ariaLabel: 'chart',
      onPick: (index: number) => picks.push(index),
    }),
  })
  app.mount(document.createElement('div'))
  return { app, series, picks, chart: charts[charts.length - 1]! }
}

describe('ChartCanvas', () => {
  it('redraws when a series is changed in place', async () => {
    const { series, chart } = mountWithSeries()
    const before = chart.setOption.mock.calls.length
    series.value[0]!.data[1] = 99
    await nextTick()
    expect(chart.option.series[0]!.data[1]).toMatchObject({ value: 99 })
    expect(chart.setOption.mock.calls.length).toBeGreaterThan(before)
  })

  it('gives ECharts a copy of the labels, because it keeps the arrays it receives', () => {
    const { chart } = mountWithSeries()
    expect(isReactive(chart.option.xAxis.data)).toBe(false)
  })

  it('picks the column under a click anywhere inside the plot, and nothing outside it', () => {
    const { chart, picks } = mountWithSeries()
    chart.handlers.click!({ offsetX: 260, offsetY: 20 }) // column 1, near the top of the plot
    chart.handlers.click!({ offsetX: 50, offsetY: 100 }) // left of the plot, where the axis labels are
    chart.handlers.click!({ offsetX: 260, offsetY: 230 }) // under the plot
    expect(picks).toEqual([1])
  })

  it('picks nothing past the last column', () => {
    const { chart, picks } = mountWithSeries()
    chart.handlers.click!({ offsetX: 400, offsetY: 100 }) // the plot's right edge, which rounds to a fourth column
    expect(picks).toEqual([])
  })

  it('lets go of the chart and both observers when it is removed', () => {
    const disconnect = vi.spyOn(MutationObserver.prototype, 'disconnect')
    const { app, chart } = mountWithSeries()
    const resize = resizeObservers[resizeObservers.length - 1]!
    app.unmount()
    expect(chart.dispose).toHaveBeenCalled()
    expect(resize.disconnect).toHaveBeenCalled()
    expect(disconnect).toHaveBeenCalled()
  })

  it('draws no lines or band, and leaves the axis to ECharts, when none is given', () => {
    const { chart } = mountWithSeries()
    expect(chart.option.series).toHaveLength(1)
    expect(chart.option.yAxis.max).toBeUndefined()
  })
})

describe('ChartCanvas with lines and a band', () => {
  function mountWithMarks(series: { label: string, data: number[], role: 'main' | 'comparison' }[] = []) {
    const band = ref({ from: 4.4, to: 5.18, label: 'Planned losses, not spare time' })
    const app = createApp({
      render: () => h(ChartCanvas, {
        labels: [],
        series,
        ariaLabel: 'chart',
        lines: [
          { label: 'Takt 5.18 min', value: 5.18, style: 'dashed', labelSide: 'above' },
          { label: 'Target cycle 4.40 min', value: 4.4, style: 'solid', labelSide: 'below' },
        ],
        band: band.value,
      }),
    })
    app.mount(document.createElement('div'))
    return { band, chart: charts[charts.length - 1]! }
  }

  it('draws each line labelled at its level, and the band between two levels with its label, with no bars at all', () => {
    const { chart } = mountWithMarks()
    const carrier = chart.option.series.at(-1)!
    expect(carrier.data).toEqual([])
    expect(carrier.markLine!.data.map(line => [line.yAxis, line.label.formatter, line.label.position, line.lineStyle.type])).toEqual([
      [5.18, 'Takt 5.18 min', 'insideEndTop', 'dashed'],
      [4.4, 'Target cycle 4.40 min', 'insideEndBottom', 'solid'],
    ])
    expect(carrier.markArea!.data).toEqual([[{ yAxis: 4.4 }, { yAxis: 5.18 }]])
    expect(carrier.markArea!.label.formatter).toBe('Planned losses, not spare time')
  })

  it('gives the value axis a top over the highest level, since ECharts sizes it from the bars alone', () => {
    const { chart } = mountWithMarks()
    expect(chart.option.yAxis).toMatchObject({ min: 0, max: 6 })
  })

  it('reaches the highest bar too, and keeps the carrier out of the legend', () => {
    const { chart } = mountWithMarks([
      { label: 'Station load', data: [3, 9], role: 'main' },
      { label: 'Capacity', data: [4, 4], role: 'comparison' },
    ])
    expect(chart.option.yAxis.max).toBe(15)
    expect(chart.option.legend.data).toEqual(['Station load', 'Capacity'])
    expect(chart.option.series).toHaveLength(3)
  })

  it('redraws when the band moves', async () => {
    const { band, chart } = mountWithMarks()
    band.value.from = 4
    await nextTick()
    expect(chart.option.series.at(-1)!.markArea!.data).toEqual([[{ yAxis: 4 }, { yAxis: 5.18 }]])
  })
})
