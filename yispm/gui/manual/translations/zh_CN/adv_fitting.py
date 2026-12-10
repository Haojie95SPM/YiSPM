# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Simplified Chinese (简体中文): the pages of :mod:`yispm.gui.manual.adv_fitting`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'advanced.linear': (
        'bfbaf06307',
        '线性拟合与多项式拟合',
        '对曲线的某一范围拟合直线或多项式，支持权重、固定系数、误差、统计量、ANOVA、残差以及置信带和预测带。',
        """
<p><m>高级处理 ▸ 拟合 ▸ 线性拟合</m> / <m>多项式拟合</m>（曲线窗口）会在曲线窗口旁打开一个窗口；该窗口保持打开，每次更改都会立即重新拟合（<i>自动更新</i>；关闭时：使用 <i>拟合</i>
按钮）。</p>
<h3>输入</h3>
<ul>
<li>按图上绘制的曲线（含窗口的处理和归一化）。<b>拟合范围</b>是图上的<b>蓝色带</b>：拖动该带或其边缘，输入 <i>从</i> / <i>到</i>，或选择 <i>整条曲线</i> / <i>缩放视图</i>。</li>
<li><i>从拟合中排除一个范围</i>会添加一条<b>红色带</b>，其中的点不参与拟合（例如超导体的能隙和相干峰，以便拟合其周围的背景；<i>关于 0 对称</i>）。</li>
</ul>
<h3>Fit Control</h3>
<ul>
<li>多项式的<b>阶数</b>（1–9）；<i>查找最佳阶数</i>用同一组点拟合所有阶数，取 BIC 最低者（比较结果——RSS、约化 χ²、调整 R²、AIC、BIC，以及各阶相对前一阶的 F 检验——见 <i>比较阶数</i>）。</li>
<li>任一系数可<b>固定</b>为某个值（例如截距 = 0：过原点的直线）。</li>
<li><i>以误差为权重</i>：无、统计权重（w = 1/|y|）、仪器权重（w = 1/σ²，σ 为图中的另一条曲线）或直接给定的权重；<i>用 √(约化 χ²) 缩放误差</i>；置信水平（95 %）；在所示 log10 坐标上的<i>表观拟合</i>（log–log 坐标上的直线：幂律）。</li>
</ul>
<h3>结果</h3>
<p>公式，按论文中的排版显示；方程；<i>参数</i>（值、标准误差、t 值、Prob&gt;|t|、LCL、UCL、单位——以及直线的 X 截距、抛物线的顶点）；<i>统计</i>；<i>ANOVA</i>；<i>协方差</i> / 相关矩阵；<i>残差</i>（常规、标准化、学生化、删除学生化——随 X、拟合值、点序变化，或以直方图显示）；<i>Find X/Y</i>（拟合曲线达到某个 Y 时的 X；某个 X 处的 Y 及其置信限）。图上显示：拟合曲线、<b>置信带</b>和<b>预测带</b>。解读方法见 [[advanced.fit-results]]。</p>
<p><i>复制报告</i>（可粘贴到电子表格的表格）；<i>创建窗口</i>：带拟合曲线和各带的数据点，或（箭头）残差、整条曲线的<b>数据 − 拟合</b>或<b>数据 ÷ 拟合</b>（扣除或除去背景），或
<i>拟合绘出的每条曲线</i>（各曲线参数的表格）。</p>
<how>
<p><b>所用数据</b>：曲线（按图上绘制，含处理和归一化）位于蓝色带内、红色带外且有数据的 <i>n</i> 个点 (<i>x</i><sub>i</sub>, <i>y</i><sub>i</sub>)；选用<i>表观拟合</i>时，则取所示坐标轴的 (log₁₀ <i>x</i>,
log₁₀ <i>y</i>)。<b>权重</b> <i>w</i><sub>i</sub>：1（无）、1/|<i>y</i><sub>i</sub>|（统计）、1/σ<sub>i</sub>²（仪器，σ 为另一条曲线）或另一条曲线的值（直接）；权重不为正的点被排除。</p>
<p><b>模型</b>：<i>m</i> 阶多项式</p>
<formula>f(x) = a<sub>0</sub> + a<sub>1</sub>x + a<sub>2</sub>x² + … + a<sub>m</sub>x<sup>m</sup> &nbsp;&nbsp; (m = 1：直线)</formula>
<p>（为保证精度，内部以中心化并缩放的变量 <i>t</i> = (<i>x</i> − <i>x</i><sub>c</sub>)/<i>s</i> 计算，再换算回 <i>x</i> 的系数。）取设计矩阵 <i>A</i><sub>ik</sub> = <i>x</i><sub>i</sub><sup>k</sup>（仅含自由系数；固定的系数移到等式左侧）和
<i>W</i> = diag(<i>w</i><sub>i</sub>)，则<b>加权线性最小二乘</b>解（直接求得，无需迭代和初始值）为</p>
<formula>â = (AᵀWA)<sup>−1</sup> AᵀW y, &nbsp;&nbsp; 使 χ² = RSS = Σ w<sub>i</sub> (y<sub>i</sub> − f(x<sub>i</sub>))² 最小</formula>
<p><b>误差</b>：Cov(â) = <i>s</i>² (<i>A</i>ᵀ<i>WA</i>)<sup>−1</sup>，勾选<i>用 √(约化 χ²) 缩放误差</i>时 <i>s</i>² = RSS/(<i>n</i> − <i>p</i>)（即约化 χ²），否则为 1；σ<sub>k</sub> = √Cov<sub>kk</sub>。设自由度 ν = <i>n</i> − <i>p</i>（<i>p</i> 为自由系数的个数），<i>T</i><sub>ν</sub> 为 Student 分布：</p>
<formula>t<sub>k</sub> = â<sub>k</sub> / σ<sub>k</sub>, &nbsp;&nbsp; Prob&gt;|t| = 2 [1 − T<sub>ν</sub>(|t<sub>k</sub>|)], &nbsp;&nbsp;
LCL, UCL = â<sub>k</sub> ∓ t<sub>crit</sub> σ<sub>k</sub>, &nbsp; t<sub>crit</sub> = T<sub>ν</sub><sup>−1</sup>(½ + level/2)</formula>
<p><b>置信带和预测带</b>在 <i>x</i> 处的宽度，其中 <b>r</b>(<i>x</i>) = (1, <i>x</i>, …, <i>x</i><sup>m</sup>)（仅取自由项）：</p>
<formula>置信带：f(x) ± t<sub>crit</sub> · se(x), &nbsp;&nbsp; se(x)² = <b>r</b>ᵀ Cov <b>r</b> &nbsp;&nbsp;&nbsp; 预测带：
f(x) ± t<sub>crit</sub> · √( se(x)² + s² ⟨1/w⟩ )</formula>
<p>直线的 <b>X 截距</b>：−<i>a</i><sub>0</sub>/<i>a</i><sub>1</sub>；抛物线的<b>顶点</b>：−<i>a</i><sub>1</sub>/(2<i>a</i><sub>2</sub>)；其误差由协方差经误差传递求得。<b>查找最佳阶数</b>：用同一组点拟合
1 … 9 阶，保留 BIC 最低者（见 [[advanced.fit-results]]）。<b>数据 − 拟合</b>、<b>数据 ÷ 拟合</b>：曲线上每个点的 <i>y</i> − <i>f</i>(<i>x</i>)、<i>y</i> / <i>f</i>(<i>x</i>)。</p>
</how>
<example title="不含能隙的背景">
<p>多项式拟合，3 阶，范围 ±10 mV，<i>从拟合中排除一个范围</i> ±2 mV（关于 0 对称）：得到能隙之下的正常态背景。<i>创建窗口 ▸ data ÷ fit</i>：能隙被归一化到平坦的背景 1 上。</p>
</example>
"""),
    'advanced.nonlinear': (
        'e0896ab3a6',
        '非线性曲线拟合',
        '用 Levenberg–Marquardt 算法拟合函数（指数函数、峰函数、S 形函数、幂律、正弦…），初始值由数据自动估计。',
        """
<p><m>高级处理 ▸ 拟合 ▸ 非线性曲线拟合</m>（曲线窗口）：在曲线窗口旁打开一个窗口，提供线性拟合中的范围带、加权、拟合曲线与各带、残差、<i>Find X/Y</i>、<i>复制报告</i>和<i>创建窗口</i>。</p>
<h3>选择函数</h3>
<p><i>设置 ▸ Function Selection</i>：类别（<i>Basic Functions</i>：全部 25 个——Allometric1、Beta、Boltzmann、dHyperbl、
ExpAssoc、ExpDec1–3、ExpGrow1–2、Gauss、GaussAmp、Hyperbl、LJForce、LJPotential、Logistic、LogNormal、Lorentz、MorseForce、
MorsePotential、Poisson、Pulse、Rational0、Sine、Voigt；或某一组：指数函数、峰函数、增长 / S 形函数、
原子间作用力…）和函数，同时给出其描述、公式（按书写形式和排版形式）和示例曲线。选定函数后，程序从范围内的点找出<b>初始值</b>；
以初始值计算的曲线以<b>虚线</b>画在图上。</p>
<h3>拟合</h3>
<ul>
<li><i>参数</i>：各参数的值（先为初始值——由 <i>初始化</i> 得到或手动输入——拟合后为拟合值）、<b>固定</b>、误差和依赖度。<i>Bounds</i>：下界和上界（&lt; 或 ≤；留空：无界）。<i>Code</i>：
函数及其初始值的计算方式。</li>
<li><i>Fit Control</i>：权重、按 √(约化 χ²) 缩放的误差、置信水平、最大迭代次数（400）和<b>容差</b>（1e-9）。</li>
<li><i>初始化</i>、<i>1 Iteration</i>、<i>拟合直至收敛</i>；消息行说明拟合是否收敛。</li>
</ul>
<p>结果：参数及其误差、t、Prob&gt;|t|、置信限和依赖度；<b>派生参数</b>及其误差（Gauss / Lorentz / Voigt 的 FWHM 和高度、sigma、面积，衰减的速率和半衰期，正弦的周期…）；
统计量、ANOVA、协方差和消息。<i>拟合绘出的每条曲线</i>会为每条曲线分别找出初始值。</p>
<h3>函数一览</h3>
<table cellspacing="0" cellpadding="3">
<tr><th align="left">函数</th><th align="left">公式</th></tr>
<tr><td>Allometric1</td><td><i>y</i> = <i>a</i>·<i>x</i><sup>b</sup></td></tr>
<tr><td>Beta</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i>·[1 + (<i>w</i><sub>2</sub> + <i>w</i><sub>3</sub> − 2)/(<i>w</i><sub>2</sub> −
1)·(<i>x</i> − <i>x</i><sub>c</sub>)/<i>w</i><sub>1</sub>]<sup>w2 − 1</sup>·[1 − (<i>w</i><sub>2</sub> + <i>w</i><sub>3</sub> −
2)/(<i>w</i><sub>3</sub> − 1)·(<i>x</i> − <i>x</i><sub>c</sub>)/<i>w</i><sub>1</sub>]<sup>w3 − 1</sup></td></tr>
<tr><td>Boltzmann</td><td><i>y</i> = <i>A</i><sub>2</sub> + (<i>A</i><sub>1</sub> − <i>A</i><sub>2</sub>) / (1 + exp((<i>x</i> −
<i>x</i><sub>0</sub>)/<i>dx</i>))</td></tr>
<tr><td>dHyperbl</td><td><i>y</i> = <i>P</i><sub>1</sub><i>x</i>/(<i>P</i><sub>2</sub> + <i>x</i>) + <i>P</i><sub>3</sub><i>x</i>/(<i>P</i><sub>4</sub>
+ <i>x</i>) + <i>P</i><sub>5</sub><i>x</i></td></tr>
<tr><td>ExpAssoc</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i><sub>1</sub>(1 − e<sup>−x/t1</sup>) + <i>A</i><sub>2</sub>(1 −
e<sup>−x/t2</sup>)</td></tr>
<tr><td>ExpDec1, 2, 3</td><td><i>y</i> = <i>y</i><sub>0</sub> + Σ<sub>k</sub> <i>A</i><sub>k</sub> e<sup>−x/tk</sup>（1、2 或 3 项）；
派生：速率 <i>k</i><sub>k</sub> = 1/<i>t</i><sub>k</sub>，半衰期 <i>t</i><sub>k</sub> ln 2</td></tr>
<tr><td>ExpGrow1, 2</td><td><i>y</i> = <i>y</i><sub>0</sub> + Σ<sub>k</sub> <i>A</i><sub>k</sub> e<sup>(x − x0)/tk</sup>；倍增
时间 <i>t</i><sub>k</sub> ln 2</td></tr>
<tr><td>Gauss</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i>/(<i>w</i>√(π/2)) · exp(−2(<i>x</i> − <i>x</i><sub>c</sub>)²/<i>w</i>²)；
面积 <i>A</i>，σ = <i>w</i>/2，FWHM = <i>w</i>√(2 ln 2)</td></tr>
<tr><td>GaussAmp</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i> exp(−(<i>x</i> − <i>x</i><sub>c</sub>)²/(2<i>w</i>²))；FWHM =
2<i>w</i>√(2 ln 2)，面积 = <i>A w</i>√(2π)</td></tr>
<tr><td>Hyperbl</td><td><i>y</i> = <i>P</i><sub>1</sub><i>x</i>/(<i>P</i><sub>2</sub> + <i>x</i>)</td></tr>
<tr><td>LJForce</td><td><i>y</i> = (12<i>E</i>/<i>d</i>)·[(<i>d</i><sub>e</sub>/<i>d</i>)<sup>12</sup> − (<i>d</i><sub>e</sub>/<i>d</i>)<sup>6</sup>]，
<i>d</i> = <i>x</i> − <i>z</i><sub>0</sub></td></tr>
<tr><td>LJPotential</td><td><i>y</i> = <i>E</i>·[(<i>d</i><sub>e</sub>/<i>d</i>)<sup>12</sup> − 2(<i>d</i><sub>e</sub>/<i>d</i>)<sup>6</sup>]，
<i>d</i> = <i>x</i> − <i>z</i><sub>0</sub></td></tr>
<tr><td>Logistic</td><td><i>y</i> = <i>A</i><sub>2</sub> + (<i>A</i><sub>1</sub> − <i>A</i><sub>2</sub>) / (1 + (<i>x</i>/<i>x</i><sub>0</sub>)<sup>p</sup>)</td></tr>
<tr><td>LogNormal</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i>/(√(2π) <i>w x</i>) · exp(−[ln(<i>x</i>/<i>x</i><sub>c</sub>)]²/(2<i>w</i>²))</td></tr>
<tr><td>Lorentz</td><td><i>y</i> = <i>y</i><sub>0</sub> + (2<i>A</i>/π) · <i>w</i> / (4(<i>x</i> − <i>x</i><sub>c</sub>)² + <i>w</i>²)；面积
<i>A</i>，FWHM <i>w</i>，高度 2<i>A</i>/(π<i>w</i>)</td></tr>
<tr><td>MorseForce</td><td><i>y</i> = −(2<i>E</i>/λ)·[e<sup>−(x − ze)/λ</sup> − e<sup>−2(x − ze)/λ</sup>]</td></tr>
<tr><td>MorsePotential</td><td><i>y</i> = <i>E</i>·[(1 − e<sup>−(x − ze)/λ</sup>)² − 1]</td></tr>
<tr><td>Poisson</td><td><i>y</i> = <i>y</i><sub>0</sub> + e<sup>−r</sup> <i>r</i><sup>x</sup> / <i>x</i>!</td></tr>
<tr><td>Pulse</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i>(1 − e<sup>−(x − x0)/t1</sup>)<sup>P</sup> e<sup>−(x − x0)/t2</sup>
（<i>x</i> &lt; <i>x</i><sub>0</sub> 时 <i>y</i> = <i>y</i><sub>0</sub>）</td></tr>
<tr><td>Rational0</td><td><i>y</i> = (<i>b</i> + <i>c x</i>) / (1 + <i>a x</i>)</td></tr>
<tr><td>Sine</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i> sin(π(<i>x</i> − <i>x</i><sub>c</sub>)/<i>w</i>)；周期 2<i>w</i></td></tr>
<tr><td>Voigt</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i> (2 ln 2/π<sup>3/2</sup>)(<i>w</i><sub>L</sub>/<i>w</i><sub>G</sub>²) ∫ e<sup>−t²</sup> /
[(√ln 2 · <i>w</i><sub>L</sub>/<i>w</i><sub>G</sub>)² + (√(4 ln 2)(<i>x</i> − <i>x</i><sub>c</sub>)/<i>w</i><sub>G</sub> − <i>t</i>)²] d<i>t</i>；
高斯型（FWHM <i>w</i><sub>G</sub>）与洛伦兹型（FWHM <i>w</i><sub>L</sub>）的卷积；FWHM ≈ 0.5346 <i>w</i><sub>L</sub> +
√(0.2166 <i>w</i><sub>L</sub>² + <i>w</i><sub>G</sub>²)</td></tr>
</table>
<how>
<p><b>所用数据</b>：与线性拟合（[[advanced.linear]]）相同的范围内的点，及其权重 <i>w</i><sub>i</sub>。</p>
<p><b>Levenberg–Marquardt</b>：参数 <b>p</b> 使 χ² = Σ <i>w</i><sub>i</sub> (<i>y</i><sub>i</sub> −
<i>f</i>(<i>x</i><sub>i</sub>; <b>p</b>))² 最小。每次迭代中，设加权残差 <i>r</i><sub>i</sub> =
√<i>w</i><sub>i</sub> (<i>y</i><sub>i</sub> − <i>f</i>(<i>x</i><sub>i</sub>))，加权雅可比矩阵 <i>J</i><sub>ij</sub> =
√<i>w</i><sub>i</sub> ∂<i>f</i>(<i>x</i><sub>i</sub>)/∂<i>p</i><sub>j</sub>（中心差分，在边界处用单侧差分），并将其各列缩放为单位长度
（<i>J̃</i> = <i>J</i> <i>D</i><sup>−1</sup>，<i>D</i> = diag(|<i>J</i><sub>·j</sub>|)），则步长 δ 满足</p>
<formula>( J̃ᵀJ̃ + λ I ) D δ = J̃ᵀ r</formula>
<p>λ 初始为 10<sup>−3</sup>。试探点 <b>p</b> + δ（限制在边界之内）若不使 χ² 增大即被接受，并将 λ 除以 10；否则将 λ 乘以 10 并重新求解该步（λ 小时：Gauss–Newton 步，在极小值附近收敛快；λ 大时：
较短的梯度下降步，在远离极小值处稳妥）。<b>收敛</b>的判据：(χ²<sub>old</sub> −
χ²<sub>new</sub>)/χ²<sub>new</sub> &lt; <i>容差</i>（10<sup>−9</sup>），或已没有任何一步能再降低 χ²；否则在达到
最大迭代次数（400）后停止。</p>
<p><b>误差</b>：由极小值处的雅可比矩阵求得，Cov = <i>s</i>² (<i>J</i>ᵀ<i>J</i>)<sup>−1</sup>（通过 <i>J̃</i> 的奇异值分解计算；缩放时 <i>s</i>² = 约化 χ²）；数据无法确定的方向（奇异值 ≈ 0）
会使相应参数的误差未知。<i>p</i><sub>j</sub> 的<b>依赖度</b>：1 − 1/[(<i>J̃</i>ᵀ<i>J̃</i>)<sup>−1</sup>]<sub>jj</sub>
（= 1 − 1/VIF）。<b>派生参数</b> <i>g</i>(<b>p</b>)：σ<sub>g</sub>² = ∇<i>g</i>ᵀ Cov ∇<i>g</i>。t、Prob&gt;|t|、置信限
和各带的求法同线性拟合，其中 <b>r</b>(<i>x</i>) = ∂<i>f</i>(<i>x</i>)/∂<b>p</b>。</p>
<p>非线性拟合找到的是<b>离初始值最近</b>的极小值：好的初始值很重要，因此程序根据数据估计初始值（峰的顶点及其半高处的宽度；指数函数的时间常数，由网格搜索得到；
正弦的频率…）。</p>
</how>
<tip>拟合不收敛时：固定一个已知的参数、缩小范围、添加边界，或重新初始化。依赖度接近 1 表示数据无法把该参数与其他参数区分开：请固定其中一个。</tip>
"""),
    'advanced.force-distance': (
        '24351720f9',
        '力-距离曲线拟合',
        '用针尖–样品作用力的模型拟合力–距离曲线：范德华力和静电吸引力，或接触力学（Hertz、Sneddon、DMT、薄膜）——得到 Hamaker 常数、杨氏模量和接触点。',
        """
<p><m>高级处理 ▸ 拟合 ▸ 力-距离曲线拟合</m>打开 [[advanced.nonlinear]] 的窗口，只是提供力–距离曲线的模型而不是基本函数：图上有同样的范围带，另有参数（固定或自由）、边界、迭代、误差、派生参数、残差和<i>创建窗口</i>。其设置单独保存。</p>
<ul>
<li><b>非接触</b>（跨越间隙 <i>D</i> = <i>x</i> − <i>x</i><sub>0</sub> 的吸引力；<i>x</i><sub>0</sub>：两表面恰好接触之处；<i>D</i> ≤ 0 的点没有取值）：球（近距离，以及任意距离）、圆锥、四棱锥、平端圆柱的范德华力（Hamaker 常数 <i>H</i>），以及电压 <i>V</i> 下球的静电吸引力。每个模型都带基线 <i>y</i><sub>0</sub>。</li>
<li><b>接触</b>（压入深度 δ = <i>x</i><sub>0</sub> − <i>x</i> &gt; 0；<i>x</i><sub>0</sub>：接触点，接触朝向<b>较小</b>的 <i>x</i>；接触点之前 <i>y</i> = <i>y</i><sub>0</sub>）：Hertz（球）、Sneddon（圆锥）、四棱锥、平冲头、DMT（含黏附的 Hertz），以及厚度为 <i>h</i> 的薄膜上的 Hertz / Sneddon 模型，薄膜粘结在硬基底上或自由放置于其上（杨氏模量 <i>E</i>、泊松比 ν、刚性针尖）。</li>
</ul>
<p>接触朝向较大 <i>x</i> 记录的曲线要先做镜像：曲线工具栏 ▸ 反转曲线(X 轴)（[[curves.processing]]）。只以乘积形式出现的量无法全部拟合——<i>H</i> 与 <i>R</i>、<i>V</i>² 与 <i>R</i>、<i>E</i> 与 √<i>R</i>——：因此针尖的半径和角度、ν 和 <i>h</i> 起初都是<b>固定</b>的（其值在参数选项卡中给出）；取消勾选<i>固定</i>即可拟合其中某一项。</p>
<how>
<p><b>所用数据</b>：范围内曲线上的点（按显示），<i>x</i> 为距离 (m)，<i>y</i> 为力 (N)；E* = <i>E</i>/(1 − ν²)。针尖的角度以度为单位（半角 α）。</p>
<p><b>非接触</b>（<i>D</i> = <i>x</i> − <i>x</i><sub>0</sub>）：</p>
<formula>球：y = y<sub>0</sub> − H R / (6 D²); &nbsp; 球，任意距离：y = y<sub>0</sub> − 2 H R³ / (3 D² (D + 2R)²)</formula>
<formula>圆锥：y = y<sub>0</sub> − H tan²α / (6 D); &nbsp; 棱锥：y = y<sub>0</sub> − 2 H tan²α / (3π D); &nbsp; 平端圆柱：y = y<sub>0</sub> − H R² / (6 D³)</formula>
<formula>静电，球：y = y<sub>0</sub> − π ε<sub>0</sub> R V² / D</formula>
<p>（任意距离的球公式是球与半空间之间成对吸引力的严格求和；当 <i>D</i> ≪
<i>R</i> 时化为第一个公式。）</p>
<p><b>接触</b>（δ = max(<i>x</i><sub>0</sub> − <i>x</i>, 0)）：</p>
<formula>Hertz: y = y<sub>0</sub> + 4/3 E* √R δ<sup>3/2</sup>; &nbsp; DMT: y = −F<sub>ad</sub> + 4/3 E* √R δ<sup>3/2</sup></formula>
<formula>Sneddon: y = y<sub>0</sub> + 2/π E* tanα δ²; &nbsp; 棱锥：y = y<sub>0</sub> + 0.7453 E* tanα δ²; &nbsp; 平冲头：
y = y<sub>0</sub> + 2 E* a δ</formula>
<p><b>薄膜</b>：Hertz 力乘以 <i>f</i>(χ)，χ = √(<i>R</i>δ)/<i>h</i>（Dimitriadis 等，2002）：</p>
<formula>f = 1 + c₁χ + c₂χ² + c₃χ³ + c₄χ⁴, &nbsp; c₁ = −2α/π, c₂ = 4α²/π², c₃ = −8(α³ + 4π²β/15)/π³, c₄ = −16α(α³ +
3π²β/5)/π⁴</formula>
<p>其中，对粘结薄膜，α = −(1.2876 − 1.4678ν + 1.3442ν²)/(1 − ν)，β = (0.6387 − 1.0277ν + 1.5164ν²)/(1 − ν)；对自由薄膜，α = −0.347(3 − 2ν)/(1 − ν)，β = 0.056(5 − 2ν)/(1 − ν)。Sneddon 力乘以 (1 + ζ·2tanα/π²·δ/<i>h</i> +
16ζ²tan²α·δ²/<i>h</i>²)，ζ = 1.7795（粘结）或 0.388（自由）（Gavara 和 Chadwick，2012）。</p>
<p><b>初始值</b>：<i>x</i><sub>0</sub> 通过搜索得到——取数据下方的间隙 <i>x</i><sub>min</sub> − <i>s</i>·跨度（<i>s</i> 在从 10<sup>−3</sup> 到 2 的对数网格上取值），或取数据范围内网格上的接触点——；对每个候选值，用线性最小二乘求出幅度（<i>H</i>、<i>V</i>²、<i>E</i>、<i>F</i><sub>ad</sub>）和基线（模型对它们是线性的）；保留最佳候选值。随后进行 [[advanced.nonlinear]] 的拟合（Levenberg–Marquardt）。</p>
<p><b>派生参数</b>：E*（接触）、<i>H</i>·<i>R</i>（范德华球）、黏附功 <i>F</i><sub>ad</sub>/(2π<i>R</i>)
（DMT）、接触刚度 2E*<i>a</i>（平冲头）。</p>
</how>
<tip>弹性模型拟合逼近曲线，黏附（DMT）拟合回撤曲线；使范围保持在小压入深度内（对球，δ ≪ <i>R</i>）。对吸引力部分，范围的起点应稍微远离跳入接触处。</tip>
"""),
    'advanced.custom': (
        'cf374e6f19',
        '自定义拟合',
        '拟合您自己以 x 的公式写出的任意函数——多行、条件、特殊函数、物理常数——并自动给出初始值。',
        """
<p><m>高级处理 ▸ 拟合 ▸ 自定义拟合</m>（曲线窗口）拟合<b>您自己写出的任意函数</b>，方式与非线性曲线拟合相同（同样的参数、固定、边界、迭代、结果、残差、复制报告、创建窗口）。</p>
<h3>Function Definition</h3>
<p>名称、描述和 <b>y 的公式</b>：可以是一个表达式（<code>y0 + A*exp(-x/t)</code>，带不带 <code>y =</code> 均可），也可以是多行——先写中间量，最后写 y：</p>
<p><code>u = (x - xc)/w</code><br><code>y = y0 + A*exp(-u^2/2)</code></p>
<ul>
<li><code>^</code> 或 <code>**</code> 表示乘方；也可使用程序自己写出的符号（<code>·</code>、<code>×</code>、
<code>−</code>、<code>²</code>、<code>√(…)</code>）；<code>#</code> 开始注释。</li>
<li>比较运算、<code>and</code> / <code>or</code> / <code>not</code>、<code>a if condition else b</code> 和
<code>where(condition, a, b)</code> 逐点起作用——可用于分段函数。</li>
<li>函数（<i>Function ▾</i>）：exp、ln / log、log10、sqrt、abs、sign、step、min、max、三角函数和双曲函数及其反函数、erf、erfc、gamma、beta、贝塞尔函数 besselj / bessely / besseli / besselk、sigmoid、
<b>fermi(E, kT)</b>、<b>voigt(x, sigma, gamma)</b>…</li>
<li>常数（<i>Constant ▾</i>，SI）：pi、kB、kB_eV、q_e、m_e、h_Planck、hbar、hbar_eV、c_light、eps0、mu0、mu_B、mu_B_eV、
G_0、Phi_0、N_A。</li>
<li><b>其他每个名称都是参数</b>，按其首次出现的顺序排列。</li>
</ul>
<p>输入片刻之后，公式会按<b>印刷形式</b>显示在输入框下方（下标、希腊字母、分式、条件的花括号）——请检查它是否与您的本意一致——随后显示其参数，或指出哪里有错、错在哪一行。</p>
<h3>参数</h3>
<p><i>Parameter Definition</i>：各参数的含义、<b>单位</b>（none、x、y、y·x、1/x、y/x、y/x²、y/x³、energy、kelvin——结果的单位，同时也是搜索其初始值所用的尺度）和<b>初始值</b>：<i>auto</i>、一个数，或由上述参数和范围内数据构成的表达式——xmin、xmax、xmid、xspan、ymin、ymax、ymean、
yspan、y_first、y_last、x_at_ymax、x_at_ymin、slope、intercept、area、baseline、peak_x、peak_height、peak_fwhm、step_x、
period（例如 <code>peak_fwhm/2.355</code>）。<i>派生参数</i>：由已拟合参数构成的量，例如 <code>FWHM =
2*sqrt(2*ln(2))*w</code>，同时给出其误差。</p>
<h3>您的函数</h3>
<p><b>无需保存</b>即被保留：修改后的函数只要能够使用，就会保留在 <i>函数</i> 列表中，上次使用的函数下次会自动恢复。<i>New</i>、<i>Delete</i>、<b>Import… / Export…</b>（<code>.yifit</code> 文件，用于在另一台计算机上使用或分享）。可作起点的示例：Gauss + line、Fermi edge、Two slopes（一个拐折）、Damped
sine。</p>
<how>
<p>公式由程序自己检查并编译：只接受数字、名称、算术运算和所列的函数——收到的他人函数文件无法运行任何其他代码。<b>自动</b>初始值：对线性进入公式的参数（幅度、偏移、斜率），在给定其余参数的值时用线性最小二乘求解——把公式写成
<i>y</i> = Σ<sub>l</sub> <i>a</i><sub>l</sub> <i>g</i><sub>l</sub>(<i>x</i>; θ) + <i>h</i>(<i>x</i>; θ)，则对给定的 θ，
<i>a</i><sub>l</sub> = argmin Σ (<i>y</i><sub>i</sub> − <i>h</i> − Σ <i>a</i><sub>l</sub><i>g</i><sub>l</sub>)² 可直接求得——；其余参数 θ 则沿其单位的尺度（位置和宽度沿 x……）搜索，使 χ² 最低。
拟合本身就是 [[advanced.nonlinear]] 的 Levenberg–Marquardt 拟合，误差和统计量也相同。</p>
</how>
<example title="费米边">
<p><code>y = y0 + A*fermi(x - E0, kB_eV*T)</code>，其中 E0 的单位为 <i>energy</i>，T 的单位为 <i>kelvin</i>（初始值 5），y0 和 A 为 auto：拟合边的位置和有效温度。</p>
</example>
"""),
    'advanced.fit-results': (
        '5c05a85721',
        '拟合结果的解读',
        '参数的误差、R²、约化 χ²、AIC / BIC、依赖度、ANOVA、各带和残差各告诉您什么。',
        """
<p>每个拟合窗口（线性、多项式、非线性、自定义、能隙、Kondo）给出同样几类结果。设有 n 个点、p 个自由参数，残差 r<sub>i</sub> = y<sub>i</sub> − f(x<sub>i</sub>)，权重 w<sub>i</sub>：</p>
<table cellspacing="0" cellpadding="4">
<tr><th align="left">结果</th><th align="left">含义</th></tr>
<tr><td valign="top"><b>标准误差</b></td><td>参数的不确定度，由协方差矩阵得出（勾选时按
√(约化 χ²) 缩放：由数据点的散布决定误差）。</td></tr>
<tr><td valign="top"><b>t 值</b>、<b>Prob&gt;|t|</b></td><td>值 / 误差，以及参数真为 0 时出现如此大的值的概率——较小（&lt; 0.05）时：说明需要该参数。</td></tr>
<tr><td valign="top"><b>LCL</b>、<b>UCL</b></td><td>所选水平（95 %）下的置信下限和置信上限。</td></tr>
<tr><td valign="top"><b>依赖度</b></td><td>其余参数能在多大程度上复现某个参数的作用（0 … 1；1 − 1/VIF）。
接近 1：数据不能确定该参数——请固定它或另一个参数。</td></tr>
<tr><td valign="top"><b>RSS</b></td><td>残差平方和 Σ w<sub>i</sub> r<sub>i</sub>²。</td></tr>
<tr><td valign="top"><b>约化 χ²</b></td><td>RSS / (n − p)：数据点相对拟合的方差。权重取真实的 1/σ² 时，好的拟合约为 1；远大于 1：模型遗漏了某些东西。</td></tr>
<tr><td valign="top"><b>R²</b>（COD）、<b>调整 R²</b></td><td>1 − RSS / TSS：拟合所解释的数据方差的比例；
调整 R² 对多余的参数作惩罚：1 − (RSS/(n − p)) / (TSS/(n − 1))。</td></tr>
<tr><td valign="top"><b>Root-MSE</b></td><td>√(约化 χ²)：数据点偏离拟合的典型偏差。</td></tr>
<tr><td valign="top"><b>AIC</b>、<b>BIC</b></td><td>n·ln(RSS/n) + 2(p + 1) 和 n·ln(RSS/n) + ln(n)·(p + 1)：用于比较对<i>同一</i>组点拟合的模型——越低越好（BIC 对多余参数的惩罚更重）。</td></tr>
<tr><td valign="top"><b>F</b>、<b>Prob&gt;F</b></td><td>模型是否显著地比什么都不解释解释得更多（ANOVA）。在
<i>比较阶数</i>中：每增加一阶是否值得。</td></tr>
<tr><td valign="top"><b>Durbin–Watson</b></td><td>相继残差相互独立时约为 2；远小于 2：
残差成串出现——模型遗漏了某种形状。</td></tr>
<tr><td valign="top"><b>置信带</b></td><td>真实曲线所在的范围（在该置信水平下）。</td></tr>
<tr><td valign="top"><b>预测带</b></td><td>新测得的点可能所在的范围——更宽，因为包含了数据点的
散布。</td></tr>
<tr><td valign="top"><b>残差</b></td><td>常规残差 r<sub>i</sub>；标准化（÷ Root-MSE）；学生化（÷ 其自身的
标准差，该标准差取决于点的杠杆值）；删除学生化（该点不参与拟合）——超出
±3：可能为离群值。</td></tr>
</table>
<how>
<p>公式如下，其中有 <i>n</i> 个点、<i>p</i> 个自由参数，ν = <i>n</i> − <i>p</i>，权重 <i>w</i><sub>i</sub>（无加权时为 1），拟合值 <i>ŷ</i><sub>i</sub>，残差 <i>r</i><sub>i</sub> = <i>y</i><sub>i</sub> −
<i>ŷ</i><sub>i</sub>：</p>
<formula>RSS = Σ w<sub>i</sub> r<sub>i</sub>², &nbsp;&nbsp; TSS = Σ w<sub>i</sub> (y<sub>i</sub> − ȳ<sub>w</sub>)², &nbsp; ȳ<sub>w</sub> = Σ
w<sub>i</sub>y<sub>i</sub> / Σ w<sub>i</sub></formula>
<p>（截距固定时，TSS 取相对固定截距而非 ȳ<sub>w</sub> 的平方和：此时 ν<sub>total</sub> = <i>n</i>，否则为 <i>n</i> − 1；截距自由时 ν<sub>model</sub> = <i>p</i> − 1，否则为 <i>p</i>）。</p>
<formula>reduced χ² = s² = RSS/ν, &nbsp; Root-MSE = s, &nbsp; R² = 1 − RSS/TSS, &nbsp; adj. R² = 1 − (RSS/ν) /
(TSS/ν<sub>total</sub>)</formula>
<formula>AIC = n ln(RSS/n) + 2(p + 1), &nbsp;&nbsp; BIC = n ln(RSS/n) + (p + 1) ln n</formula>
<formula>F = [ (TSS − RSS)/ν<sub>model</sub> ] / (RSS/ν), &nbsp;&nbsp; Prob&gt;F = 1 − F<sub>νmodel, ν</sub>(F)</formula>
<formula>Durbin–Watson = Σ<sub>i≥2</sub> (e<sub>i</sub> − e<sub>i−1</sub>)² / Σ e<sub>i</sub>², &nbsp; e<sub>i</sub> = √w<sub>i</sub>
r<sub>i</sub>，按 x 的顺序</formula>
<p><b>ANOVA</b>：模型（ν<sub>model</sub>，TSS − RSS）、误差（ν，RSS）、总计（ν<sub>total</sub>，TSS），每个平方和还除以其自由度（均方），并给出 F 和 Prob&gt;F。<b>残差</b>，其中杠杆值
<i>h</i><sub>i</sub>（加权设计矩阵或雅可比矩阵 <i>J</i> 的帽子矩阵 <i>H</i> = <i>J</i>(<i>J</i>ᵀ<i>J</i>)<sup>−1</sup><i>J</i>ᵀ 的对角元）：</p>
<formula>标准化：√w<sub>i</sub> r<sub>i</sub>/s, &nbsp;&nbsp; 学生化：√w<sub>i</sub> r<sub>i</sub> / (s√(1 −
h<sub>i</sub>)) = ρ<sub>i</sub>, &nbsp;&nbsp; 删除学生化：ρ<sub>i</sub> √( (ν − 1)/(ν − ρ<sub>i</sub>²) )</formula>
<p><b>Pearson r</b>（线性拟合）：<i>x</i> 与 <i>y</i> 的加权相关系数。t 值、置信限和各带：见
[[advanced.linear]]。</p>
</how>
<tip>务必查看<b>残差图</b>：好的拟合使残差随机分布在零附近。残差中出现波动、斜率或峰，就说明模型缺少了什么，无论 R² 是多少（对平滑曲线的拟合很差时，R² 往往也有 0.99）。</tip>
<note>误差的计算假定各点相互独立且模型正确。若锁相时间常数长于点间距，则所测各点相互关联：真实误差比所示的更大。</note>
"""),
    'advanced.peaks': (
        'f9660d87ef',
        '峰/谷与基线',
        '一个向导：扣除或除以基线，然后寻找、测量并积分峰和谷——并由超导体的相干峰得到其能隙。',
        """
<p><m>高级处理 ▸ 峰/谷与基线</m>（曲线窗口）在曲线窗口旁打开<b>峰分析器</b>：
顶部是其各页的导航图（点击某一页即可跳转），<i>上一个</i> / <i>下一步</i> / <i>完成</i>，右侧是扣除基线后曲线的<b>预览</b>，
其中峰（▼ 红色）和谷（▲ 蓝色）带编号，并显示其 FWHM 和面积。</p>
<ol>
<li><b>目标</b>：<i>Integrate Peaks</i>、<i>Create Baseline</i>、<i>Subtract Baseline</i> 或 <i>Find Peaks</i>（后续各页随之而定）；
曲线；范围（蓝色带）；<i>应用于</i>本曲线或所有已绘制的曲线；<i>重新计算</i>：Auto 或 Manual。</li>
<li><b>基线模式</b>（图上以虚线显示）：<i>Constant</i>（范围内的最小值、最大值、平均值、中位数，或一个数值），
<i>User Defined</i>（锚点——<i>查找</i>自动放置锚点，可添加 / 删除 / 拖动，<i>吸附到谱</i>；用直线、样条、PCHIP、Akima 或多项式连接），
<i>Use Existing Dataset</i>（任一窗口中的曲线，例如高于 T<sub>c</sub> 时的谱），<i>XPS (Shirley)</i>、<i>End Points Weighted</i>、
<i>Straight Line</i>、<i>Asymmetric Least Squares
Smoothing</i>（λ、不对称度 p、迭代次数）、<i>Polynomial (exclude a range)</i>（在红色带之外拟合）、<i>无</i>。</li>
<li><b>基线处理</b>：<i>扣除</i>（y − 基线）或 <i>Divide</i>（y ÷ 基线：背景变为 1）；基线可平滑或平移。</li>
<li><b>Find Peaks</b>：峰、谷或两者；<i>Local Maximum</i>、<i>Window Search</i>、<i>1st Derivative</i> 或 <i>2nd
Derivative</i>（也可找出肩峰）；可先做 Savitzky–Golay 平滑；最小高度、<b>突出度</b>（调高可排除噪声）、间距、峰的数目；
点击即可<i>添加</i> / <i>移除</i>峰。表格：中心、高度、FWHM、突出度；若 0 V 两侧都有峰，则给出相干峰的
<b>Δ = (V₊ − V₋)/2</b>、其中心、两峰高度之比以及归一化的零偏压值。</li>
<li><b>Integrate Peaks</b>：积分界限取峰与基线相交处（或到下一个峰之间的谷）或中心 ± 半宽；面积、占总面积的份额、质心。</li>
<li><b>完成</b>：生成处理后曲线的窗口（峰已标注）、曲线连同其基线的窗口、仅基线的窗口；以及峰的表格。</li>
</ol>
<how>
<p><b>所用数据</b>：范围内按所绘制方式取得的曲线数据点，按 <i>x</i> 排序（无数据的点略去）。</p>
<p><b>基线</b> <i>b</i>(<i>x</i>)：</p>
<ul>
<li><i>Constant</i>：范围内 <i>y</i> 的最小值、最大值、平均值或中位数，或输入的数值。<i>Straight Line</i>：在两个 X 处通过曲线
（每个值取若干点的平均）。<i>End Points Weighted</i>：用最小二乘法对两端的点（各取一定百分比的点）拟合多项式。
<i>Polynomial (exclude a range)</i>：用最小二乘法对红色带之外的点拟合所选阶数的多项式。<i>Use Existing Dataset</i>：另一条曲线，
线性插值。<i>User Defined</i>：锚点之间用直线、三次样条、PCHIP、Akima 或最小二乘多项式连接（端点锚点以外取常数）。</li>
<li><i>Asymmetric Least Squares</i>（Eilers &amp; Boelens）：使下式最小的光滑曲线 <i>z</i></li>
</ul>
<formula>Σ<sub>i</sub> w<sub>i</sub> (y<sub>i</sub> − z<sub>i</sub>)² + λ Σ<sub>i</sub> (z<sub>i+1</sub> − 2z<sub>i</sub> + z<sub>i−1</sub>)²,
&nbsp;&nbsp; λ = 10<sup>平滑度</sup></formula>
<p>作为稀疏线性方程组 (<i>W</i> + λ<i>D</i>ᵀ<i>D</i>) <i>z</i> = <i>W y</i> 求解；然后在 <i>y</i><sub>i</sub> &gt; <i>z</i><sub>i</sub> 处取
<i>w</i><sub>i</sub> = <i>p</i>（不对称度），在其下方取 1 − <i>p</i>，再次求解，直到权重不再变化（最多为给定的迭代次数）——
曲线贴着数据的底部，位于峰之下（对谷则贴着顶部）。</p>
<ul>
<li><i>XPS (Shirley)</i>：从 <i>y</i><sub>a</sub>（左端）到 <i>y</i><sub>b</sub>（右端），迭代直到不再变化：</li>
</ul>
<formula>b(x) = y<sub>b</sub> + (y<sub>a</sub> − y<sub>b</sub>) · S(x) / S(x<sub>a</sub>), &nbsp;&nbsp; S(x) = 从 x 到右端的 ∫ (y − b) dx′</formula>
<p><b>处理</b>：<i>y</i>′ = <i>y</i> − <i>b</i>（扣除；参考水平 0）或 <i>y</i>′ = <i>y</i> / <i>b</i>（Divide；参考水平 1）。</p>
<p><b>寻峰</b>（在 <i>s</i> = ±<i>y</i>′ 上进行，峰取 +，谷取 −；可先用二阶 Savitzky–Golay 滤波器平滑）：<i>Local Maximum</i>——
高于两侧相邻点的点；<i>Window Search</i>——等于其周围 2<i>w</i> + 1 个点中最大值的点；<i>1st Derivative</i>——
d<i>s</i>/d<i>x</i> 由 &gt; 0 变为 ≤ 0 之处；<i>2nd Derivative</i>——−d²<i>s</i>/d<i>x</i>² 的极大值（也包括肩峰）。
低于最小高度或最小突出度、或与更高的峰相距小于间距的候选峰被舍弃。</p>
<p>位于点 <i>i</i> 的<b>每个峰</b>：<b>中心</b>是通过点 <i>i</i> − 1、<i>i</i>、<i>i</i> + 1 的抛物线
<i>a</i>(<i>x</i> − <i>x</i><sub>i</sub>)² + <i>b</i>(<i>x</i> − <i>x</i><sub>i</sub>) + <i>c</i> 的顶点：<i>x</i><sub>c</sub> =
<i>x</i><sub>i</sub> − <i>b</i>/2<i>a</i>，其值为 <i>c</i> − <i>b</i>²/4<i>a</i>；<b>高度</b> <i>H</i> = 该值 − 参考水平；
<b>突出度</b>是该峰高出“两侧将其与更高峰隔开的两个最低点中较高者”的量；<b>FWHM</b> = <i>x</i><sub>R</sub> − <i>x</i><sub>L</sub>，
即曲线在两侧穿过参考水平 + <i>H</i>/2 之处（线性插值）。</p>
<p><b>积分</b>：在界限 <i>x</i><sub>1</sub>、<i>x</i><sub>2</sub> 之间用梯形法，</p>
<formula>面积 = ∫<sub>x1</sub><sup>x2</sup> (y′ − ref) dx, &nbsp;&nbsp; 质心 = ∫ x (y′ − ref) dx / ∫ (y′ − ref) dx, &nbsp;&nbsp;
份额 = 面积 / Σ 面积</formula>
<p><b>由相干峰得到的能隙</b>：0 V 两侧各自最高的峰，位于 <i>V</i><sub>+</sub> 和 <i>V</i><sub>−</sub>：
Δ = (<i>V</i><sub>+</sub> − <i>V</i><sub>−</sub>)/2，中心 (<i>V</i><sub>+</sub> + <i>V</i><sub>−</sub>)/2，高度比
<i>H</i><sub>+</sub>/<i>H</i><sub>−</sub>，以及曲线在中心处的值。</p>
</how>
<example title="使超导能隙对称">
<p>倾斜的背景会使能隙在 +V 和 −V 处看起来不同。选择 <i>Polynomial (exclude a range)</i>，把红色带放在能隙及其相干峰上
（<i>关于 0 对称</i>），阶数 2–3，然后选 <i>Divide</i>：两侧的正常态电导都变为 1，再由相干峰读出 Δ。</p>
</example>
"""),
    'advanced.gap': (
        'f34e25157f',
        '超导能隙拟合',
        '拟合超导体的能隙：BCS、Dynes、能隙分布、各向异性与有节点的能隙、双能隙或三能隙、McMillan、拆对——包括热展宽和锁相展宽，以及最佳拟合。',
        """
<p><m>高级处理 ▸ 超导能隙 ▸ SC 能隙拟合</m>——作用于曲线窗口、线谱图或栅压图的谱剖切（拟合跟随其光标）或网格的谱。
窗口具有非线性拟合的参数、固定、边界、初始化、1
Iteration、拟合直至收敛、残差、Find X/Y、复制报告和创建窗口。</p>
<h3>Gap Model——态密度 N</h3>
<p><b>BCS</b>；<b>Dynes</b>（Γ：准粒子寿命展宽）；带<b>高斯能隙分布</b>的 Dynes；
在柱状费米面上平均的能隙——<b>各向异性 s 波</b> Δ₀(1 + a·cos 4θ) 或 Δ₀(1 + a·cos 2θ)、
<b>d 波</b> Δ₀·cos 2θ（线节点）、<b>d + s</b>、<b>d + is</b>（手性，无节点）；在球状费米面上的 <b>p 波极态</b>和
<b>轴态 / 手性态</b>；<b>双能隙</b>（权重 w）、<b>三能隙</b>、<b>s 波 + d 波</b>；<b>McMillan 双带</b>模型
（带间散射 Γ₁₂、Γ₂₁；Δ₂ = 0：近邻效应诱导的能隙）；拆对——<b>Abrikosov–Gor'kov</b>（ζ；ζ ≥ 1 时无能隙）
和 <b>Maki</b>（ζ、塞曼能、自旋–轨道散射）。每个模型都给出其公式（文本与排版形式）、参考文献和形状。</p>
<fig name="gap">BCS、Dynes（Γ = 0.1 Δ）以及在 k·T = 0.15 Δ 下展宽的 BCS 的态密度，由程序的能隙模型计算。</fig>
<h3>Temperature &amp; Broadening</h3>
<ul>
<li>在输入温度下的<b>热展宽</b> −∂f/∂E（FWHM 3.5 k·T），<b>固定或拟合</b>（即有效温度，它也会吸收其他展宽）。</li>
<li><b>超导针尖</b>（Δ<sub>tip</sub>、Γ<sub>tip</sub>）：计算两个超导体之间的电流并求导——峰位于 Δ + Δ<sub>tip</sub>。</li>
<li><b>锁相调制展宽</b>，仅在勾选其复选框时启用（每个新窗口中均不勾选）：真实的 dI/dV 与峰值振幅为 a（= √2 × rms）的调制所对应的
半圆 (2/πa²)·√(a² − V²) 卷积，a 固定或拟合。</li>
<li>偏压偏移 V₀；无能隙部分的比例 p；T<sub>c</sub>（用于 2Δ/k·T<sub>c</sub>）；更细的能量网格。</li>
</ul>
<h3>背景与范围</h3>
<p><i>背景</i> B(V)：无（数据已归一化）、常数、线性、二次、三次（与能隙一同拟合）、通过能隙以外各点的平滑<b>样条</b>，
或<b>另一条曲线</b>（正常态）× 一个系数。<i>Data Selection</i>：拟合的范围（<i>设置范围</i>：中心 ± k·Δ）和一个被排除的范围。</p>
<h3>最佳拟合</h3>
<p><b>最佳拟合</b>尝试 ±k·Δ（2、3、4、6、8）的范围和整条曲线，每个都从多组初始值出发；保留相对于数据点噪声的约化 χ² 最低的范围
（5 % 以内取最宽者），然后选取 BIC 最低的背景（常数、线性、二次）；所有候选结果都会列出。</p>
<p>结果：带误差的参数；派生参数（Δmax、Δmin、Γ/Δ、k·T、能量分辨率、2Δ/k·T<sub>c</sub>、拆对时的谱能隙、McMillan 能隙…）；
包含数据点噪声 σ 和 χ²/σ² 的统计量。<i>创建窗口</i>还会给出<b>除以背景</b>后的数据和拟合、<b>未展宽的态密度</b>，
以及——对线谱图和栅压图——<b>拟合了图中每一条谱</b>的结果（各参数随位置或栅压的变化）。</p>
<how>
<p><b>所用数据</b>：范围内按所绘制方式取得的曲线 (<i>V</i><sub>i</sub>, <i>G</i><sub>i</sub>)，使用所选的权重；
能量 <i>E</i> 的单位与偏压相同（V 对应 eV）。</p>
<p><b>模型</b>（正常金属针尖）：</p>
<formula>G(V) = B(V) · [ N<sub>p</sub> ⊗ (−∂f/∂E) ⊗ K<sub>lock-in</sub> ](V − V<sub>0</sub>), &nbsp;&nbsp; N<sub>p</sub> = (1 − p) N + p</formula>
<p>其中 <i>p</i> 为无能隙部分的比例。态密度 <i>N</i>(<i>E</i>) 都建立在 Dynes 形式之上</p>
<formula>N<sub>Dynes</sub>(E; Δ, Γ) = Re[ (E + iΓ) / √((E + iΓ)² − Δ²) ] &nbsp;&nbsp; (BCS: Γ = 0, Re[|E|/√(E² − Δ²)])</formula>
<table cellspacing="0" cellpadding="3">
<tr><td>高斯分布</td><td>∫ <i>P</i>(Δ′) <i>N</i><sub>Dynes</sub>(<i>E</i>; Δ′, Γ) dΔ′, <i>P</i> ∝ exp(−(Δ′ − Δ)²/2σ<sub>Δ</sub>²)
（Δ′ = Δ ± 4σ<sub>Δ</sub>，略去负能隙）</td></tr>
<tr><td>各向异性 s（4 重、2 重对称）</td><td>⟨<i>N</i><sub>Dynes</sub>(<i>E</i>; Δ<sub>0</sub>(1 + <i>a</i> cos 4θ), Γ)⟩<sub>θ</sub>，或 cos 2θ</td></tr>
<tr><td>d 波</td><td>⟨<i>N</i><sub>Dynes</sub>(<i>E</i>; Δ<sub>0</sub> cos 2θ, Γ)⟩<sub>θ</sub></td></tr>
<tr><td>d + s / d + is</td><td>Δ(θ) = Δ<sub>d</sub> cos 2θ + Δ<sub>s</sub> / |Δ(θ)|² = Δ<sub>d</sub>² cos² 2θ + Δ<sub>s</sub>²</td></tr>
<tr><td>p 波极态 / 轴态</td><td>Δ = Δ<sub>0</sub> cos θ / |Δ| = Δ<sub>0</sub> sin θ，在球面上平均（对 cos θ 均匀取样）</td></tr>
<tr><td>双能隙</td><td><i>w N</i><sub>Dynes</sub>(<i>E</i>; Δ<sub>1</sub>, Γ<sub>1</sub>) + (1 − <i>w</i>) <i>N</i><sub>Dynes</sub>(<i>E</i>; Δ<sub>2</sub>, Γ<sub>2</sub>)</td></tr>
<tr><td>三能隙</td><td>(<i>N</i><sub>1</sub> + <i>r</i><sub>2</sub><i>N</i><sub>2</sub> + <i>r</i><sub>3</sub><i>N</i><sub>3</sub>)/(1 + <i>r</i><sub>2</sub> +
<i>r</i><sub>3</sub>)</td></tr>
<tr><td>s + d</td><td><i>w N</i><sub>Dynes</sub>(<i>E</i>; Δ<sub>s</sub>, Γ<sub>s</sub>) + (1 − <i>w</i>)⟨<i>N</i><sub>Dynes</sub>(<i>E</i>; Δ<sub>d</sub> cos 2θ,
Γ<sub>d</sub>)⟩<sub>θ</sub></td></tr>
<tr><td>McMillan</td><td>Δ<sub>1</sub>(<i>E</i>) = [Δ<sub>1</sub> + Γ<sub>12</sub>Δ<sub>2</sub>(<i>E</i>)/√(Δ<sub>2</sub>(<i>E</i>)² − <i>E</i>²)] / [1 +
Γ<sub>12</sub>/√(Δ<sub>2</sub>(<i>E</i>)² − <i>E</i>²)]（以及 1 ↔ 2），<i>N</i> = <i>w</i> Re[<i>E</i>/√(<i>E</i>² − Δ<sub>1</sub>(<i>E</i>)²)] +
(1 − <i>w</i>) Re[<i>E</i>/√(<i>E</i>² − Δ<sub>2</sub>(<i>E</i>)²)]，在每个能量处自洽求解</td></tr>
<tr><td>Abrikosov–Gor'kov</td><td><i>u</i> = (<i>E</i> + iΓ)/Δ + ζ <i>u</i>/√(1 − <i>u</i>²), <i>N</i> = Re[<i>u</i>/√(<i>u</i>² − 1)]</td></tr>
<tr><td>Maki</td><td><i>u</i><sub>±</sub> = (<i>E</i> ∓ <i>h</i> + iΓ)/Δ + ζ <i>u</i><sub>±</sub>/√(1 − <i>u</i><sub>±</sub>²) + <i>b</i>(<i>u</i><sub>∓</sub> −
<i>u</i><sub>±</sub>)/√(1 − <i>u</i><sub>∓</sub>²), <i>N</i> = ½ Σ<sub>±</sub> Re[<i>u</i><sub>±</sub>/√(<i>u</i><sub>±</sub>² − 1)]</td></tr>
</table>
<p>（⟨ ⟩<sub>θ</sub>：在能隙对称性重复的区间内，取各小区间中点处角度的平均。）</p>
<p><b>能量网格</b>：步长 <i>h</i> = 数据点间距中位数的一半（<i>更细的能量网格</i>：四分之一），最大为 Δ/25。
每种态密度都由其原函数在每个单元 [<i>E</i> − <i>h</i>/2, <i>E</i> + <i>h</i>/2] 上<b>精确求平均</b>，</p>
<formula>N̄(E) = [ P(E + h/2) − P(E − h/2) ] / h, &nbsp;&nbsp; P(E) = Re[ √(z − Δ) · √(z + Δ) ], &nbsp; z = E + iΓ</formula>
<p>因此在任何温度下都能正确处理 BCS 奇点，即使峰比网格还窄。</p>
<p><b>展宽</b>（在网格上做离散卷积，卷积核同样在每个单元上求平均并归一化为总和 1）：热展宽，
−∂<i>f</i>/∂<i>E</i> = 1/(4<i>kT</i> cosh²(<i>E</i>/2<i>kT</i>))（FWHM 3.5255 <i>kT</i>），在 ±20 <i>kT</i> 范围内取
½ tanh(<i>E</i>/2<i>kT</i>) 的差值；锁相展宽，即半圆</p>
<formula>K<sub>lock-in</sub>(V) = (2/πa²) √(a² − V²) &nbsp; 当 |V| ≤ a, &nbsp;&nbsp; a = √2 × V<sub>mod, rms</sub></formula>
<p><b>超导针尖</b>：两种态密度之间的电流，</p>
<formula>I(V) ∝ ∫ N<sub>tip</sub>(E − eV) · N<sub>s</sub>(E) · [ f(E − eV) − f(E) ] dE, &nbsp;&nbsp; G = dI/dV</formula>
<p>（由 <i>N</i> − 1 与 <i>f</i> 的 FFT 相关计算，再数值求导），然后施加锁相卷积核。网格上的结果在
<i>V</i><sub>i</sub> − <i>V</i><sub>0</sub> 处线性插值。</p>
<p><b>背景</b> <i>B</i>(<i>V</i>)：1（无）；<i>G</i><sub>0</sub> + <i>G</i><sub>1</sub><i>V</i> + <i>G</i><sub>2</sub><i>V</i>² +
<i>G</i><sub>3</sub><i>V</i>³（直到所选阶数，与能隙一同拟合）；<i>s</i> × 平滑样条（平滑度由广义交叉验证确定），
通过距能隙中心超过 2Δ 的点，并除以估计的态密度；或 <i>s</i> × 另一条曲线。参数用 Levenberg–Marquardt 法拟合（[[advanced.nonlinear]]）。</p>
<p><b>噪声与最佳拟合</b>：数据点围绕光滑曲线的离散程度，由其二阶差分求得，
σ = 1.4826 · med |Δ²<i>y</i>| / √6（对白噪声，二阶差分的方差为 6σ²）。最佳拟合保留约化 χ²/σ² 最低的范围
（在最佳值 5 % 以内取最宽者），然后选取 BIC 最低的多项式背景。</p>
<p><b>派生量</b>：<i>kT</i> = <i>k</i><sub>B</sub><i>T</i>；2Δ/<i>k</i><sub>B</sub><i>T</i><sub>c</sub>；Γ/Δ；能量分辨率
（热展宽与锁相展宽宽度的合成）；对各向异性能隙，给出 θ 上的 Δ<sub>max</sub>、Δ<sub>min</sub>。</p>
</how>
<tip>非必要时不要拟合温度：Δ、Γ 和 T 相互牵制（注意观察相关性）。先输入真实温度并将其固定；再放开它，看是否需要有效温度。</tip>
"""),
    'advanced.gap-batch': (
        '358258fb08',
        '多曲线拟合（能隙与近藤系列）',
        '许多曲线——温度或磁场系列——用能隙拟合或 Kondo 拟合窗口的设置逐条拟合；给出参数随曲线或随名称中数字的变化。',
        """
<p><m>高级处理 ▸ 超导能隙 ▸ 多曲线拟合</m>：按与超导能隙拟合窗口相同的流程拟合多条曲线。
<m>高级处理 ▸ Kondo 共振 ▸ 多曲线拟合</m>：与之相同，但使用 Kondo 拟合窗口的设置（其线形、温度、锁相、背景...）——
它是一个独立的窗口，与能隙的窗口并列；其范围是每条曲线共振附近的 ±k·HWHM。</p>
<ol>
<li><b>已打开窗口和数据浏览器中的曲线</b>：工作区中的每一条曲线——曲线窗口中的曲线、线谱图和栅压图的谱剖切、网格的谱——按窗口列出，
每条都可勾选（<i>全部</i>、<i>无</i>、<i>刷新</i>）；在 <i>Files selected in the data browser</i> 下，还列出数据浏览器中选中、
但未在窗口中打开的谱——每个文件取一个<b>通道</b>（在列表下方选择；初始为窗口中绘制的 dI/dV 信号），按文件中读取的原样。
列表<b>跟随浏览器</b>：在浏览器中选中更多文件（Ctrl / Shift + 点击），它们就会被加入并勾选；已排除的曲线保持排除。
取消勾选<i>同时包括数据浏览器中选中的文件</i>，则只列出窗口中的曲线。拟合窗口需要一个窗口：若只勾选了浏览器中的文件，
<i>建立拟合窗口</i>会在一个窗口中打开其中的第一个。</li>
<li><b>拟合</b>：一个已打开的能隙拟合（或 Kondo 拟合）窗口的设置，在列表中选择并以摘要显示（模型、温度、针尖、锁相、背景、范围、
固定参数、边界、加权、最佳拟合设置）。<i>在第一条勾选的曲线上建立拟合窗口</i>会打开一个窗口：在那里设置并测试，然后再回来。</li>
<li><b>对每条曲线</b>：初始值（由每条曲线自行求得、取拟合窗口中的值，或取<b>上一条曲线的结果</b>——适用于缓慢变化的系列）、
范围（拟合窗口的范围，或每条曲线能隙附近的 ±k·Δ——Kondo 拟合则为其共振附近的 ±k·HWHM），然后<i>拟合直至收敛</i>或<b>最佳拟合</b>。</li>
<li><b>结果</b>：一张表格（每个参数及其误差，然后是派生量——FWHM、近藤温度、Γ/Δ…——及其误差、范围、背景、R²、χ²/σ²、状态；
<i>复制表格</i>），每幅图上以虚线绘制的拟合，以及<i>创建窗口</i>：每个参数随曲线编号的变化，或——箭头——随
<b>名称中的数字</b>的变化（相邻名称之间第一个不同的数字：例如 "gap_1.5K_001.dat"、"gap_3K_002.dat"… 中 Δ 随温度的变化）。</li>
</ol>
<how>
<p><b>所用数据</b>：每条勾选的曲线，按其在窗口中绘制的方式取得（对浏览器中的文件，则为所选通道在文件中的原始数据）。
<b>计算</b>：对每条曲线 <i>c</i> = 1, 2, … 依次进行，与所选窗口完全相同的拟合（[[advanced.gap]] 或 [[advanced.kondo]]：
相同的模型、展宽、背景、固定参数、边界、权重），初始值 <b>p</b><sub>c</sub><sup>(0)</sup> = 由曲线 <i>c</i> 估计的值、窗口中的值，
或上一条曲线的结果 <b>p̂</b><sub>c−1</sub>；范围为窗口的范围，或为曲线 <i>c</i> 估计的能隙（共振）附近的 ±<i>k</i>·Δ（±<i>k</i>·HWHM）。
<b>结果</b>：每个参数和派生量及其标准误差（如 [[advanced.fit-results]] 所述）。<b>名称中的数字</b>：比较各名称，
从每个名称中读出它们之间第一个不同的数字（例如 "gap_1.5K_001"、"gap_3K_002" 中的 1.5 和 3）。</p>
</how>
<example title="Δ(T)">
<p>打开一个温度系列的谱，在最低温度的谱上设置能隙拟合（温度拟合，或对每个文件输入温度），以 <i>previous curve's result</i>
运行多曲线拟合并选最佳拟合：创建窗口 ▸ 随名称中的数字，即得到 Δ 随 T 的变化，可直接与 BCS 的 Δ(T) 比较。</p>
</example>
<example title="近藤共振随温度或磁场的变化">
<p>打开一个吸附原子的温度（或磁场）系列谱，在其中一条上设置 Kondo 拟合（Fano 或 Frota，输入温度），Kondo 共振 ▸ 多曲线拟合：
创建窗口 ▸ 随名称中的数字，即得到宽度 Γ（以及 T_K、E_K、q…）随 T 或 B 的变化——例如宽度的费米液体展宽，
或劈裂线形的塞曼劈裂 ΔZ 随磁场的变化。</p>
</example>
"""),
    'advanced.kondo': (
        '9f2bfe535d',
        'Kondo 拟合',
        '拟合磁性杂质的近藤共振：Lorentz、Fano 和 Frota 线形，可在磁场下劈裂，包括各种展宽，并给出近藤温度。',
        """
<p><m>高级处理 ▸ Kondo 共振 ▸ Kondo 拟合</m>——作用于曲线窗口、线谱图或栅压图的谱剖切或网格的谱——拟合磁性杂质（吸附原子、分子）的
近藤共振，用法与能隙拟合相同（参数、固定、边界、初始化、拟合直至收敛、<b>最佳拟合</b>、残差、复制报告、创建窗口）。</p>
<h3>Kondo Model——线形 R，ε = (E − E<sub>K</sub>)/Γ</h3>
<ul>
<li><b>Lorentz</b> 1/(1 + ε²)：对称的峰或谷。</li>
<li><b>Fano</b> (q + ε)²/(1 + ε²) − 1：隧穿进入共振态与隧穿进入衬底相互干涉——|q| ≫ 1 时为峰，q = 0 时为谷，
q ≈ ±1 时不对称；Γ 为半宽。</li>
<li><b>Frota</b> Re[e<sup>iφ</sup>·√(iΓ<sub>F</sub>/(E − E<sub>K</sub> + iΓ<sub>F</sub>))]：数值重整化群给出的近藤共振形状，
其尾部比 Lorentz 线形衰减更慢；φ 为 Fano 相位；半宽为 2.542·Γ<sub>F</sub>。</li>
<li>在<b>磁场</b>下：Fano 和 Frota 共振<b>劈裂</b>为两个，相距 Δ<sub>Z</sub>（塞曼能）。</li>
</ul>
<fig name="kondo">q = 0、1、3 时的 Fano 线形（已缩放）以及 Frota 线形，由程序的近藤模型计算。</fig>
<p><i>Temperature &amp; Broadening</i>：热展宽（固定或拟合）、锁相展宽（仅在勾选时启用）、更细的网格——拟合得到的宽度是<b>本征</b>宽度。
<i>背景</i>：无、常数、线性、二次、三次，或另一条曲线 × 一个系数。<i>最佳拟合</i>：范围 ±k·HWHM（3、5、8、12、20）和整条曲线，
多组初始值，然后选取 BIC 最低的背景。</p>
<h3>近藤温度</h3>
<p>给出三种约定：k<sub>B</sub>T<sub>K</sub> = HWHM（T = 0 时的宽度，适用于 T ≪ T<sub>K</sub>）；温度 T 下的
<b>费米液体</b>宽度，FWHM = √((2π·k<sub>B</sub>T)² + (2·k<sub>B</sub>T<sub>K</sub>)²)（共振比 π·k<sub>B</sub>T 更窄时为空）；
对 Frota 线形，采用 <b>Jacob</b> 的宽度（Phys. Rev. B 108, L161109 (2023)），给出 Wilson 定义的 T<sub>K</sub>。
只比较同一约定下的 T<sub>K</sub> 值。</p>
<how>
<p><b>所用数据</b>：范围内按所绘制方式取得的曲线，使用其权重。</p>
<p><b>模型</b>：</p>
<formula>G(V) = B(V) + A · [ R ⊗ (−∂f/∂E) ⊗ K<sub>lock-in</sub> ](V)</formula>
<p>其中线形为（ε = (<i>E</i> − <i>E</i><sub>K</sub>)/Γ）：</p>
<formula>Lorentz: R = 1/(1 + ε²) &nbsp;&nbsp; Fano: R = (q + ε)²/(1 + ε²) − 1 &nbsp;&nbsp; Frota: R = Re[ e<sup>iφ</sup> √( iΓ<sub>F</sub> / (E −
E<sub>K</sub> + iΓ<sub>F</sub>) ) ]</formula>
<formula>磁场劈裂: R(E) = ½ [ F(E − Δ<sub>Z</sub>/2) + F(E + Δ<sub>Z</sub>/2) ]</formula>
<p>（<i>F</i> 为 Fano 或 Frota 线形。）线形由其原函数在能量网格的每个单元上精确求平均（步长：数据点间距的一半——更细：四分之一——
最大为半宽的十分之一），因此比网格步长还窄的共振也能正确处理；然后与 [[advanced.gap]] 中的热展宽和锁相卷积核卷积；
<i>B</i>(<i>V</i>) 为多项式（与共振一同拟合）或 <i>s</i> × 另一条曲线。拟合采用 Levenberg–Marquardt 法
（[[advanced.nonlinear]]）；最佳拟合与能隙拟合相同，范围为 ±<i>k</i>·HWHM。</p>
<p><b>宽度与近藤温度</b>（Lorentz 和 Fano 线形 HWHM = Γ，Frota 线形 HWHM = √(3 + √12) Γ<sub>F</sub> = 2.542 Γ<sub>F</sub>）：</p>
<formula>k<sub>B</sub>T<sub>K</sub> = HWHM &nbsp;&nbsp;&nbsp; 费米液体: T<sub>K</sub> = √( HWHM² − (π k<sub>B</sub>T)² ) / k<sub>B</sub> &nbsp;
(由 FWHM = √((2πk<sub>B</sub>T)² + (2k<sub>B</sub>T<sub>K</sub>)²))</formula>
<formula>Jacob (Frota): HWHM(T) = √( a Δ<sub>K</sub>² + b Δ<sub>K</sub> √(Δ<sub>K</sub>² + τ²) + c τ² ), &nbsp; τ = π k<sub>B</sub>T, &nbsp;
T<sub>K</sub> = Δ<sub>K</sub> / (1.542 k<sub>B</sub>)</formula>
<p>其中 <i>a</i> = 1 + √3，<i>b</i> = 2 + √3，<i>c</i> = √3/2；Δ<sub>K</sub> 通过对在 <i>T</i> 下测得的 HWHM 求解此方程得到
（共振比其热宽度更窄时无解）。<i>创建窗口</i>给出<b>扣除背景</b>后的数据和拟合（仅共振部分），以及并列显示的未展宽线形与展宽后的线形。</p>
</how>
"""),
}
