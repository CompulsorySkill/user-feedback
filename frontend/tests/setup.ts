/**
 * jsdom 不做 SVG 排版：@unovis 的坐标轴在 preRender 里量文本长度与包围盒，
 * 缺这两个 API 会在 requestAnimationFrame 回调里抛 TypeError，变成测试结束后的
 * 未捕获异常（整轮 test 判失败）。这里统一补一个「量不出来」的实现。
 */
Object.defineProperty(SVGElement.prototype, 'getComputedTextLength', {
  value: () => 0,
  configurable: true,
});

Object.defineProperty(SVGElement.prototype, 'getBBox', {
  value: () =>
    ({
      x: 0,
      y: 0,
      width: 0,
      height: 0,
      top: 0,
      left: 0,
      right: 0,
      bottom: 0,
      toJSON: () => ({}),
    }) as DOMRect,
  configurable: true,
});
