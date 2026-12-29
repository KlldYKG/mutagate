# D · 固定行为簇下的反事实解释

`mutagate contribution --matrix matrix.json --remove both --remove below --format html --output review.html`。取消勾选查看哪些证据丢失。下方贡献表固定在初始组合。--mode raw 按完整行计，默认 behavior 每个参考簇只计一次。--select 限制可用测试，参考簇不随选择重算。

覆盖博弈中，每个单元的收益归随机排列里首个捕获它的组。若有 k 组能捕获，它们各获 1/k，线性叠加即精确 Shapley 值。--samples 5000 --seed 7 可附加排列模拟和样本均值标准误。单组移除损失只计独占单元。联合额外损失只计恰好两组共同保障的单元。结果只反映选择样本和给定分组，不建议自动删测试。
