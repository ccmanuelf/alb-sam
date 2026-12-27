// Which segment of a stacked column a point falls on. The segments stand bottom to top in series order, each from the
// total of those below it to that total plus its own value; an empty layer (null) takes no height.

/** The series whose segment holds the value in that column, or null for a point below 0 or above the column's top. */
export function layerAt(series: { data: (number | null)[] }[], column: number, value: number): number | null {
  if (!(value >= 0))
    return null
  let bottom = 0
  for (const [layer, one] of series.entries()) {
    const height = one.data[column] ?? 0
    if (height > 0 && value < bottom + height)
      return layer
    bottom += height
  }
  return null
}
