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

describe('ChartCanvas stacked', () => {
  function mountStackedChart(selectedSegment: { column: number, layer: number } | null = null) {
    const picks: [number, number | null][] = []
    const app = createApp({
      render: () => h(ChartCanvas, {
        labels: ['Station 1', 'Station 2'],
        series: [
          { label: 'Step 1 of each station', data: [0.23, 0.6], role: 'main', names: ['S10', 'S20'], texts: ['0,23', '0,6'] },
          { label: 'Step 2 of each station', data: [0.18, null], role: 'main', names: ['S25', null], texts: ['0,18', null] },
        ],
        badIndexes: [1],
        ariaLabel: 'chart',
        stacked: true,
        selectedSegment,
        lines: [{ label: 'Target cycle 0.80 min', value: 0.8, style: 'solid', labelSide: 'below' }],
        onPick: (index: number, layer: number | null) => picks.push([index, layer]),
      }),
    })
    app.mount(document.createElement('div'))
    return { picks, chart: charts[charts.length - 1]! }
  }

  function mountStacked(selectedSegment: { column: number, layer: number } | null = null) {
    return mountStackedChart(selectedSegment).chart.option as unknown as {
      yAxis: Drawn['yAxis']
      series: { stack?: string, data: ({ value: number | string, name?: string, itemStyle?: { color: string } } | number)[] }[]
      tooltip: { trigger: string, formatter: (item: unknown) => string }
      legend: { show: boolean }
    }
  }

  it('shows a segment\'s value in its tooltip as the page writes it, in the page\'s decimal mark', () => {
    const option = mountStacked()
    const second = option.series[1]!.data[0]!
    expect(option.tooltip.formatter({ data: second, value: 0.18 })).toBe('S25: 0,18')
  })

  it('tells which segment a click falls on: the column, and the layer at that height', () => {
    const { chart, picks } = mountStackedChart()
    // The fake plot: column = (x - 150) / 100, value = 200 - y. Column 0 holds 0.23 then 0.18 above it.
    chart.handlers.click!({ offsetX: 150, offsetY: 199.9 }) // value 0.1: the first segment
    chart.handlers.click!({ offsetX: 150, offsetY: 199.7 }) // value 0.3: the second, from 0.23 to 0.41
    chart.handlers.click!({ offsetX: 150, offsetY: 199.5 }) // value 0.5: above the bar, no segment
    chart.handlers.click!({ offsetX: 250, offsetY: 199.9 }) // column 1, value 0.1: its one segment
    expect(picks.map(([column, layer]) => [column, layer])).toEqual([[0, 0], [0, 1], [0, null], [1, 0]])
  })

  it('draws the selected segment in the selected color, and only that one', () => {
    // jsdom loads no stylesheet, so the three tokens a bar can take are set here.
    const root = document.documentElement.style
    root.setProperty('--primary', 'cobalt')
    root.setProperty('--chart-1', 'gray')
    root.setProperty('--destructive', 'red')
    const option = mountStacked({ column: 0, layer: 1 })
    const color = (layer: number, column: number) => (option.series[layer]!.data[column] as { itemStyle: { color: string } }).itemStyle.color
    // S10 below it stays gray; S25, selected, is cobalt; S20 in station 2, past the line, stays red.
    expect([color(0, 0), color(1, 0), color(0, 1)]).toEqual(['gray', 'cobalt', 'red'])
    for (const name of ['--primary', '--chart-1', '--destructive'])
      root.removeProperty(name)
  })

  it('stacks every series into one bar per column, an empty layer left empty, and names each segment', () => {
    const option = mountStacked()
    expect(option.series.slice(0, 2).map(series => series.stack)).toEqual(['columns', 'columns'])
    expect(option.series[1]!.data.map(item => (item as { value: unknown }).value)).toEqual([0.18, '-'])
    expect(option.series[0]!.data.map(item => (item as { name?: string }).name)).toEqual(['S10', 'S20'])
    expect(option.legend.show).toBe(false)
    expect(option.tooltip.trigger).toBe('item')
    expect(option.tooltip.formatter({ data: { name: 'S25' }, value: 0.18 })).toBe('S25: 0.18') // no text given: the value
  })

  it('sizes the value axis to the columns\' totals, not to one segment', () => {
    // Totals 0.41 and 0.6, line 0.8: the top clears 0.8 × 1.15 = 0.92, in steps of 0.2, so 1.
    expect(mountStacked().yAxis).toMatchObject({ min: 0, max: 1 })
  })
})
