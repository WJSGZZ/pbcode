# pbcode

[English](README.md) · [规范](SPEC.zh.md) · [Specification](SPEC.md)

**一行字就是一卦。** 发在聊天里、记在笔记里、印成二维码都行，任何支持 PBC 的程序都能把同一卦原样排出来。

```text
PB100-0G208-5VV2D-BC8D0-C1G62-0510Q-D68
```

这是一卦梅花易数：2026 年 12 月 10 日 14:03:27（东八区），报数 3、8、5。[在 PBlossom 里打开 →](https://wjsgzz.github.io/PBlossom/?pbc=PB1000G2085VV2DBC8D0C1G620510QD68)

排盘软件一般各存各的格式，卦要换个地方，往往只能截图。PBC 给“卦本身”定了一个公开格式，卦就能在不同软件、AI 工具和人之间传来传去。

## 好在哪里

- **准**：码里存的是起卦参数（占法、钟面时间、时区偏移、报数、经度、手动改动），不是排好的盘。盘每次现算，码永远不会过时。
- **一卦一码**：同样的输入永远编出同一个码，可以当记录的编号，用来查重。
- **抄错能发现**：Crockford Base32 加 bech32m 校验，89 个字符以内的码，4 个以内的字符抄错一定查得出，还会指出大概错在第几位，但不替你瞎猜。
- **经得起时间**：编号只增不改，不认识的附注跳过，不认识的关键信息直接停下。今天发出的码，以后永远按原意解读。
- **小**：一个文件，不依赖任何库，不到 600 行。

目前支持梅花易数、小六壬、大六壬。可选附注：问事、最多 3 个标签、反馈。

很多卦可以存成一个**卦例集**：纯文本，每行一条卦码，`#` 开头写说明（[规范 §13](SPEC.zh.md#13-卦例集)）。卦例库就能分享、合并、批量研究。

## 快速开始

```bash
npm install @wjsgzz/pbcode
```

```js
const pbc = require('@wjsgzz/pbcode')

const code = pbc.encode({
  method: 'meihua',
  time: { y: 2026, mo: 12, d: 10, h: 14, mi: 3, s: 27 }, // 钟面时间
  numbers: [3, 8, 5],
})
pbc.format(code) // 'PB100-0G208-5VV2D-BC8D0-C1G62-0510Q-D68'

pbc.decode('pb100-0g208-5vv2d-bc8d0-c1g62-0510q-d68').cast
// { method: 'meihua', time: { y: 2026, mo: 12, d: 10, h: 14, mi: 3, s: 27 }, numbers: [3, 8, 5] }
```

不用 npm 的话，直接复制 [`index.js`](index.js)。它是普通的 CommonJS 文件，类型定义在 [`index.d.ts`](index.d.ts)。

## 用别的语言实现

照着 [SPEC.zh.md](SPEC.zh.md) 写，再跑一遍 [`test/`](test/) 里的 JSON 样例：10 条固定样例、18 条必须拒收、1 条必须跳过。全部通过，就是一个合格的 PBC 实现。

Python 版在 [`python/`](python/) 目录：同一套样例全部通过，并和 JavaScript 版逐个比对过几千个随机卦和抄错的卦码，结果一致。

## 谁在用

- [PBlossom](https://github.com/WJSGZZ/PBlossom)：网页版梅花易数和六壬排盘。复制 PBC、分享链接、导出图上的二维码都是 PBC。

你的程序也能读写 PBC 的话，提个 issue，我们把它加进这个列表。新占法（六爻、奇门遁甲……）和新字段的编号，也在 issue 里登记。

## 开发

```bash
npm test
```

`index.js` 从 PBlossom 的源码同步而来，PBlossom 线上跑的就是这份代码；修改先在那边落地。

## 许可

MIT
