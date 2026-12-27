// The top of a chart's value axis when it carries lines or a band (ChartCanvas): ECharts sizes the axis from the bars
// alone, so a level above every bar, or a chart with no bars, needs the top given.
//
// The top is a whole number of steps, a step being 1, 2 or 5 times a power of ten, at least 15% over the highest
// value, so the highest line's label has room above it and the axis reads in round numbers.
export function axisTop(values: number[]): number {
  const top = Math.max(...values.filter(Number.isFinite), 0) * 1.15
  if (!(top > 0))
    return 1
  const power = 10 ** (Math.floor(Math.log10(top)) - 1)
  const step = [1, 2, 5, 10, 20, 50].map(n => n * power).find(n => n >= top / 5)!
  return Number((Math.ceil(top / step - 1e-9) * step).toPrecision(12))
}
