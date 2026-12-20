# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Simplified Chinese (简体中文): the pages of :mod:`yispm.gui.manual.ch_reference`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'reference': (
        'b14d17e925',
        '参考',
        '列表与查阅：每个菜单项和按钮、快捷键、单位、文件类型、故障排除、术语表、程序的构成、许可证以及如何引用本程序。',
        """
<p>这些页面用于查阅，而不是通读。前两页在每次显示时都由正在运行的程序生成，
因此始终与程序完全一致。</p>
"""),
    'reference.menus': (
        'bda96edbbd',
        '所有菜单项',
        '每个菜单的每一项，附有其图标、快捷键、说明以及讲解它的页面。',
        """
<p>本程序菜单中的每一项，按其当前的样子列出：其工具栏图标（如有）、键盘快捷键、功能
（程序自身的说明，指向该项时也显示在状态栏中），以及本手册中讲解它的页面。</p>
"""),
    'reference.toolbars': (
        '27405be303',
        '工具栏',
        '主工具栏、图像工具栏和曲线工具栏的每个按钮，按组列出，附有其图标和说明。',
        """
<p>主工具栏和两个上下文工具栏（[[windows.toolbars]]）的按钮，按程序中的顺序和
分组列出（视图 ▸ 自定义工具栏 可更改两者）。带下拉列表的按钮显示其第一个工具；其列表中的
其他工具以 ↳ 标出。</p>
"""),
    'reference.shortcuts': (
        '45ddc78984',
        '键盘快捷键',
        '程序和本手册的所有组合键。',
        """
<h3>主窗口</h3>
<table cellspacing="0" cellpadding="4">
<tr><td><k>Ctrl+O</k></td><td>文件 ▸ 打开</td></tr>
<tr><td><k>Ctrl+Shift+O</k></td><td>文件 ▸ 启发式打开</td></tr>
<tr><td><k>Ctrl+Shift+S</k></td><td>文件 ▸ 另存为</td></tr>
<tr><td><k>Ctrl+B</k></td><td>文件 ▸ 数据浏览器（再开一个）</td></tr>
<tr><td><k>Ctrl+C</k></td><td>编辑 ▸ 复制</td></tr>
<tr><td><k>Ctrl+V</k></td><td>编辑 ▸ 粘贴（复制的窗口）</td></tr>
<tr><td><k>Ctrl+Shift+V</k></td><td>编辑 ▸ 粘贴剖面</td></tr>
<tr><td><k>Ctrl+D</k></td><td>处理 ▸ 创建副本</td></tr>
<tr><td><k>Ctrl+Z</k></td><td>处理 ▸ 撤销上一次处理</td></tr>
<tr><td><k>F1</k></td><td>帮助 ▸ 用户手册</td></tr>
</table>
<h3>工作时</h3>
<table cellspacing="0" cellpadding="4">
<tr><td><k>Esc</k></td><td>取消正在进行的鼠标工具（缩放、剖面、局部平面、选择点…）</td></tr>
<tr><td><k>Backspace</k></td><td>删除最后画出的区域或点（局部平面、选择点 / 区域、去除斑点、2D FFT 的滤波
区域）</td></tr>
<tr><td><k>Shift</k> + 拖动</td><td>正方形区域（缩放）或水平 / 垂直线（剖面）</td></tr>
<tr><td><k>Delete</k></td><td>删除在图上选中的文字、剖面或定位标记；曲线图上的文字或箭头</td></tr>
<tr><td><k>Arrow keys</k></td><td>将图上最后画出或点击的剖面线（或其被点击的点）移动图像的一个像素，按住 <k>Shift</k> 为十个；
移动线图 / 栅压图的光标或所选剖切；在调色板设置中浏览调色板</td></tr>
<tr><td><k>F2</k></td><td>编辑图例列表中所选的名称（曲线绘制设置）</td></tr>
<tr><td><k>F5</k></td><td>数据浏览器：刷新文件夹和文件列表</td></tr>
<tr><td><k>Enter</k></td><td>数据浏览器：打开所选文件</td></tr>
</table>
<h3>本手册</h3>
<table cellspacing="0" cellpadding="4">
<tr><td><k>Ctrl+F</k></td><td>搜索</td></tr>
<tr><td><k>Esc</k></td><td>清除搜索（在搜索框中）</td></tr>
<tr><td><k>Alt+Left</k> / <k>Alt+Right</k></td><td>后退 / 前进</td></tr>
<tr><td><k>Ctrl+Page Up</k> / <k>Ctrl+Page Down</k></td><td>目录中的上一页 / 下一页</td></tr>
<tr><td><k>Ctrl++</k> / <k>Ctrl+−</k>、<k>Ctrl</k> + 滚轮</td><td>放大 / 缩小文字</td></tr>
</table>
"""),
    'reference.units': (
        '32d9408cc4',
        '单位、数值与数值输入',
        'SI 单位与词头、短长度使用埃、带单位输入数值、任意单位。',
        """
<ul>
<li>数值以 <b>SI 单位</b>存储——m、V、A、S（西门子）、Hz、N、s——由文件读取器换算，并以合适的
词头书写：f、p、n、µ、m、k、M、G（例如 340 pS、1.1 mV、200 nA）。</li>
<li><b>小于 1 nm 的长度以埃书写</b>（1 Å = 0.1 nm）：0.2125 nm → 2.125 Å，而 2.2 nm 仍以 nm 书写；小于 1 µm 的长度
以 nm 书写。</li>
<li>在输入数值的地方可以加上单位和词头：<i>500 pS</i>、<i>0.7 mV</i>、<i>700 µV</i>、<i>2 nm</i>；用
<b>u</b> 代替 µ。单独的数字采用字段旁显示的单位（在曲线图上：坐标轴显示的单位，例如 nS）。无法识别的
数值以红色显示。</li>
<li>程序不认识的单位（例如以任意单位表示的锁相输出）写作 <b>a.u.</b>；归一化后的谱
也以 a.u. 表示。</li>
<li>QPI 窗口中的能量以 meV 表示；波矢以 1/Å（小图像）或 1/nm 表示，采用所选的约定（2π/λ、1/λ
或 π/λ）。</li>
<li>电导量子 G₀ = 2e²/h = 77.48 µS；k<sub>B</sub> = 86.17 µeV/K（热展宽的 FWHM ≈ 3.5 k<sub>B</sub>T，
例如 4 K 时为 1.2 meV）。</li>
<li>高度默认<b>相对于其最小值</b>显示（[[start.concepts]]）。</li>
</ul>
"""),
    'reference.files': (
        '940b8d959e',
        '程序写入的文件',
        '程序自有的文件类型及其各自包含的内容。',
        """
<table cellspacing="0" cellpadding="4">
<tr><th align="left">文件</th><th align="left">包含的内容</th><th align="left">生成方式</th></tr>
<tr><td valign="top"><code>Name.yisession</code> + <code>Name_files/</code></td><td>一个会话：窗口列表（文本），以及
文件夹中每个窗口各一个 <code>.yidata</code> 文件，外加其文件头和设置（可读的 <code>.json</code>）</td>
<td valign="top">文件 ▸ 会话 ▸ 保存</td></tr>
<tr><td valign="top"><code>.yidata</code></td><td>一个窗口：其数据（精确值）、文件头以及所有设置</td>
<td valign="top">另存为 ▸ 处理后的 SPM 数据；会话</td></tr>
<tr><td valign="top"><code>.mpp</code></td><td>一部影片：其各帧和窗口的设置</td><td valign="top">创建影片；
另存为 ▸ 影片</td></tr>
<tr><td valign="top"><code>.txt</code> / <code>.dat</code> / <code>.matrix</code></td><td>数据矩阵（带或不带
<code>#</code> 文件头）或曲线的数据列</td><td valign="top">另存为；批量导出</td></tr>
<tr><td valign="top"><code>.png</code> <code>.tif</code> <code>.jpg</code></td><td>图片，附有以 dpi 表示的分辨率</td>
<td valign="top">另存为；批量导出</td></tr>
<tr><td valign="top"><code>.svg</code> <code>.pdf</code></td><td>矢量图形</td><td valign="top">另存为；批量导出</td></tr>
<tr><td valign="top"><code>.lut</code></td><td>调色板（红、绿、蓝的控制点）</td><td valign="top">调色板
设置；调色板生成器</td></tr>
<tr><td valign="top"><code>.pal</code> <code>.cpal</code></td><td>供其他程序使用的调色板</td><td valign="top">调色板
生成器</td></tr>
<tr><td valign="top"><code>.yistyle</code></td><td>曲线图的外观（曲线绘制设置）</td><td valign="top">曲线绘制
设置 ▸ 保存…</td></tr>
<tr><td valign="top"><code>.yiimagestyle</code></td><td>图的外观（图像绘制设置）</td><td valign="top">图像绘制
设置 ▸ 保存…</td></tr>
<tr><td valign="top"><code>.yifit</code></td><td>您自定义的拟合函数</td><td valign="top">自定义拟合 ▸ 导出…</td></tr>
<tr><td valign="top"><code>.stl</code></td><td>用于 3D 打印的实体</td><td valign="top">3D 设置 ▸ 输出 ▸ 保存 STL…</td></tr>
<tr><td valign="top"><code>.csv</code></td><td>线谱的一个剖切</td><td valign="top">右键单击图 ▸ 导出</td></tr>
</table>
<p>程序的设置（窗口位置、上次的选择、<m>文件 ▸ 设置</m>中的选项）保存在操作系统的用户设置存储中，
而不是保存在数据旁的文件里。数据浏览器保存在磁盘上的预览是小 <code>.png</code>
文件，位于<m>设置 ▸ 预览缓存</m>的缓存文件夹中（默认为用户的本地缓存文件夹）——
这些文件都不是必需的：删除它们只意味着需要重新绘制预览（[[files.representation]]）。</p>
<how>
<p><code>.yidata</code> 文件包含 NumPy 数组和 JSON 文本——绝不包含可执行代码——因此从他人处收到的文件
可以放心打开。同一格式也用于在剪贴板上传递窗口（在正在运行的程序副本之间复制 / 粘贴）。</p>
</how>
"""),
    'reference.troubleshooting': (
        '6ce2604169',
        '故障排除与常见问题',
        '常见的意外情况及其应对方法。',
        """
<h3>某个工具呈灰色不可用</h3>
<p>该工具不适用于活动窗口或最后点击的图：例如选中图时的曲线工具、曲线图上的
图像工具、影片窗口以外的影片工具、没有曲线时的拟合。请点击正确的图（所显示的工具栏——图像或
曲线——表明所选的是哪种图）。状态栏通常会说明需要什么。</p>
<h3>图全是一种颜色</h3>
<p>少数极端像素拉伸了色标。双击色标条 ▸ <i>两端饱和</i>（[[display.zscale]]），
或去除尖峰（[[process.nonlinear]] ▸ 中值、[[process.mask]] ▸ 离群值），或使用 [[process.equalize]]。</p>
<h3>图像倾斜、弯曲或有条纹</h3>
<p>[[process.plane]]（倾斜）、二阶拟合（弯曲）、[[process.flatten]]（沿扫描线的条纹）、去除疤痕（短
条纹）。</p>
<h3>我的谱的能隙没有以 0 V 为中心</h3>
<p>勾选 <i>Bias auto offset</i>（[[curves.offset]]）。这需要与谱一起记录的电流。</p>
<h3>拟合不收敛或给出荒谬的结果</h3>
<p>再次<i>初始化</i>；将范围缩小到该特征；固定已知的参数（温度、背景）；添加边界；
检查相关性（接近 1：固定所涉及的参数之一）。对于能隙和近藤共振，可尝试<i>最佳拟合</i>。参见
[[advanced.fit-results]]。</p>
<h3>矢量副本在演示文稿中显示不正确</h3>
<p>用“复制增强型图元文件”（或“带标尺复制增强型图元文件”）粘贴；取消组合后即可编辑；复制前以 cm 设置曲线图的尺寸，而不是
事后缩放图片（[[display.figures]]）。</p>
<h3>粘贴呈灰色不可用</h3>
<p>剪贴板中没有本程序的窗口：请先复制一个窗口（任何复制命令都会携带其窗口）。</p>
<h3>预览很慢</h3>
<p>云文件夹中仅在线保存的文件会在预览时下载；<i>停止</i>可停止读取；较小的预览读取的是
相同的文件（耗时的是读取）。无法访问的网络驱动器只会延迟它自己的文件夹。</p>
<h3>文件打不开</h3>
<p>请查看<m>帮助 ▸ 支持的文件格式</m>。如果该格式不在列表中，可在 [[files.heuristic]] 中描述它。如果该格式
在列表中但仍然失败，加载后的消息会说明原因——请告知作者（[[reference.about]]）。</p>
<h3>会话打开时缺少某些窗口</h3>
<p><code>.yisession</code> 文件与其 <code>Name_files</code> 文件夹必须放在一起（同一文件夹、同一名称）。打开会话时
会列出缺失的窗口文件。</p>
<h3>缩放或剖面拒绝处理图像</h3>
<p>该图像有 log10 坐标轴（图像绘制设置）：在图像上绘制的鼠标工具需要线性坐标轴。</p>
"""),
    'reference.glossary': (
        'b3167a318b',
        '术语表',
        '程序和本手册中使用的物理和技术术语。',
        """
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><b>STM</b></td><td>扫描隧道显微镜：尖锐的针尖在导电表面上扫描；在偏压 V 下二者之间的隧穿
电流 I 随距离呈指数变化。</td></tr>
<tr><td valign="top"><b>形貌</b></td><td>在反馈保持电流恒定时记录的针尖高度 Z
（恒流模式）：表面高度与其电子态卷积后的图像。</td></tr>
<tr><td valign="top"><b>恒高</b></td><td>关闭反馈，记录电流：一幅电流图像。</td></tr>
<tr><td valign="top"><b>偏压（样品偏压）</b></td><td>样品与针尖之间的电压；样品加正偏压时探测
空态，加负偏压时探测占据态。</td></tr>
<tr><td valign="top"><b>设定值</b></td><td>测谱之前（以及扫描期间）反馈回路保持针尖时所用的偏压和电流。</td></tr>
<tr><td valign="top"><b>STS</b></td><td>扫描隧道谱：断开反馈、扫描偏压时测得的电流或 dI/dV
——局域态密度的探针。</td></tr>
<tr><td valign="top"><b>dI/dV</b>、<b>LDOS</b></td><td>微分电导，近似正比于样品在能量 eV 处的局域态
密度（LDOS）。</td></tr>
<tr><td valign="top"><b>锁相放大器</b></td><td>直接测量 dI/dV：在偏压上叠加一个小的正弦调制（振幅 V<sub>mod</sub>），
并检测电流在该频率上的分量。它会使谱特征展宽约
V<sub>mod</sub>。</td></tr>
<tr><td valign="top"><b>CITS</b>、<b>网格谱</b></td><td>在网格的每个点上测一条谱：每个偏压下的 dI/dV
图。</td></tr>
<tr><td valign="top"><b>线谱</b></td><td>沿一条线测得的谱：信号随位置和偏压变化的图。</td></tr>
<tr><td valign="top"><b>正向 / 反向</b></td><td>扫描线或扫描的两个方向。</td></tr>
<tr><td valign="top"><b>漂移、蠕变</b></td><td>针尖相对于样品的缓慢运动（热漂移、压电陶瓷的延迟
响应），会使图像畸变。</td></tr>
<tr><td valign="top"><b>AFM</b>、<b>ncAFM (FM-AFM)</b></td><td>原子力显微镜；在其调频（非接触）
模式下，振荡悬臂的频移 Δf 反映力梯度。</td></tr>
<tr><td valign="top"><b>KPFM</b>、<b>CPD</b></td><td>开尔文探针力显微镜：针尖与样品之间的接触电势差，
即静电力最小时的偏压。</td></tr>
<tr><td valign="top"><b>FFT</b></td><td>快速傅里叶变换：将图像内容表示为空间频率；周期性图案给出
斑点。</td></tr>
<tr><td valign="top"><b>布拉格峰</b></td><td>傅里叶变换中由原子晶格产生的斑点（一个倒格子
矢量）。</td></tr>
<tr><td valign="top"><b>QPI</b></td><td>准粒子干涉：电子被缺陷散射形成的驻波，可在 dI/dV
图中看到；其傅里叶变换揭示能带结构。</td></tr>
<tr><td valign="top"><b>CDW</b>、<b>PDW</b></td><td>电荷密度波（电子密度的周期性调制，常伴有
晶格畸变）；配对密度波（超导能隙的周期性调制）。</td></tr>
<tr><td valign="top"><b>莫尔</b></td><td>两个略有失配或相对扭转的晶格形成的长周期图案（例如扭转
双层）。</td></tr>
<tr><td valign="top"><b>公度</b></td><td>波矢为晶格矢量的简单分数的调制（Q =
(m/n)·G）。</td></tr>
<tr><td valign="top"><b>超导能隙 Δ</b></td><td>超导体费米能级附近的能隙，两侧在 ±Δ 处有
<b>相干峰</b>。</td></tr>
<tr><td valign="top"><b>Dynes Γ</b></td><td>由准粒子有限寿命导致的 BCS 态密度
展宽。</td></tr>
<tr><td valign="top"><b>近藤共振</b></td><td>传导电子屏蔽磁性杂质自旋所产生的、位于费米能级处的窄峰或窄谷；
其宽度给出近藤温度 T<sub>K</sub>。</td></tr>
<tr><td valign="top"><b>Fano 因子 q</b></td><td>隧穿进入分立态与隧穿进入连续态之比：它
决定共振的形状（峰、谷、不对称）。</td></tr>
<tr><td valign="top"><b>G₀</b></td><td>电导量子 2e²/h = 77.48 µS。</td></tr>
<tr><td valign="top"><b>RMS</b></td><td>均方根：偏离均值的偏差的 √(平方的平均)。</td></tr>
<tr><td valign="top"><b>PSD</b></td><td>功率谱密度：高度的方差在各空间频率上的分布。</td></tr>
<tr><td valign="top"><b>Otsu 阈值</b></td><td>将数值最佳地分成两组的阈值（两组之间方差
最大）。</td></tr>
<tr><td valign="top"><b>分水岭</b></td><td>一种从种子（峰顶）生长区域并沿山谷将其分开的
分割方法。</td></tr>
<tr><td valign="top"><b>Levenberg–Marquardt</b></td><td>非线性最小二乘拟合的标准迭代算法。</td></tr>
<tr><td valign="top"><b>约化 χ²</b></td><td>每个自由度的加权残差平方和（参见
[[advanced.fit-results]]）。</td></tr>
<tr><td valign="top"><b>a.u.</b></td><td>任意单位。</td></tr>
</table>
"""),
    'reference.code': (
        'a68549dba0',
        '程序的构成',
        '供开发本程序的人员参考：程序的组成部分、设计原则、数据模型、各功能所在的位置、在脚本中使用程序，以及如何保持本手册为最新。',
        """
<p>本程序用 Python 编写，使用 Qt 工具包（PySide6）、用于绘图的 pyqtgraph、用于计算的 NumPy 和 SciPy、
用于排版公式和颜色映射的 Matplotlib，以及用于 HDF5 文件的 h5py。其代码分为四个部分：</p>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><code>yispm/core/</code></td><td>数据模型（<code>data.py</code>：ImageData、SpectrumData、GridData、Channel、
Axis）、单位（<code>units.py</code>）、数据集与字节的转换（<code>serialize.py</code>）、会话（<code>session.py</code>）。不含
界面代码。</td></tr>
<tr><td valign="top"><code>yispm/io/</code></td><td>文件读取器，每种文件格式一个文件夹，在
<code>registry.py</code> 中注册（格式检测、<code>load_file</code>）；本程序的文件（<code>native.py</code>）；启发式打开
（<code>heuristic.py</code>）。</td></tr>
<tr><td valign="top"><code>yispm/processing/</code></td><td>所有计算，以作用于数组的普通函数实现：调平和滤波
（<code>image.py</code>、<code>filters.py</code>、<code>defects.py</code>、<code>masks.py</code>）、谱（<code>spectra.py</code>、
<code>lockin.py</code>）、傅里叶（<code>fourier2d.py</code>）、几何、剖面、分析、颗粒、台面、曲率、
曲线图工具（<code>graphs.py</code>）、拟合
（<code>fitting.py</code>、<code>nonlinear.py</code>、<code>custom_fit.py</code>）、峰、能隙、近藤、栅压、QPI、漂移、
Lawler–Fujita、GPA、谱学图、力解卷积、KPFM、影片、网格。不含界面代码。</td></tr>
<tr><td valign="top"><code>yispm/gui/</code></td><td>各窗口：<code>main_window.py</code>（菜单、工具栏、工作区）、
<code>data_windows.py</code> 和 <code>line_window.py</code>（数据窗口）、每个工具窗口一个模块、剪贴板和
导出、调色板，以及本手册（<code>manual/</code>）。</td></tr>
</table>
<p>本手册的每一页都在<b>代码位置</b>下列出其工具所在的模块。</p>
<h3>设计原则</h3>
<ol>
<li>无论何种仪器，读取器都返回相同的对象；界面和分析从不关心格式的
细节。</li>
<li>处处使用 SI 单位，由读取器换算；未知单位记为 <i>a.u.</i></li>
<li>图像：<code>data[0, 0]</code> 是显示时左上角的像素；反向扫描已经镜像。网格为
<code>[y, x, sweep]</code>。</li>
<li>完整的文件头与数据一起保存。</li>
<li><code>core/</code> 和 <code>io/</code> 不使用 Qt，因此可以在脚本中使用。</li>
</ol>
<h3>在脚本或笔记本中使用</h3>
<p><code>from yispm.io import load_file</code><br>
<code>from yispm.processing import subtract_plane, flatten_simple</code><br>
<code>for dataset in load_file("scan.sxm"):</code><br>
<code>&nbsp;&nbsp;&nbsp;&nbsp;print(dataset.summary())</code><br>
<code>&nbsp;&nbsp;&nbsp;&nbsp;z = flatten_simple(subtract_plane(dataset.channels[0].data), "median")</code></p>
<h3>处理历史的工作方式</h3>
<p>图像窗口保存 <code>history</code>，即步骤列表（<code>processing/image.py</code> 中 <code>IMAGE_STEPS</code>
的键）；<code>apply_history</code> 计算所显示的内容。新的图像处理包括 <code>processing/</code> 中的一个函数、
<code>IMAGE_STEPS</code> 中的一个条目，以及 <code>MainWindow._build_process_menu</code> 中的一个菜单动作。
窗口在 <code>view_state()</code> 中保存其显示设置，并在 <code>apply_view_state()</code> 中恢复，
复制和会话都会用到它们。</p>
<h3>保持本手册为最新</h3>
<p>手册是程序的一部分（<code>yispm/gui/manual/</code>）：每章一个模块（<code>ch_*.py</code>），页面
用带有少量扩展的 HTML 编写（<code>markup.py</code>），示例图片用程序自身的函数生成
（<code>figures.py</code>）。<b>程序的每次更改都会更新相应页面</b>：新工具会得到说明（功能、
用法、工作原理、示例），每个新菜单项都列在其页面的 <code>where</code> 中——当某个菜单项没有页面、
某个链接无处可去或某个页面提到其他软件时，测试就会失败。</p>
<p>本手册也有西班牙语和简体中文版本（<code>translations/es/</code>、<code>translations/zh_CN/</code>，
由 <code>translation.py</code> 读取）：其中每一页都保存着所翻译英文页面的指纹。英文页面此后有改动的，
在重新翻译之前以英文显示——测试会列出这些页面，从而保证每次改动
也能反映到译文中。</p>
"""),
    'reference.about': (
        '6672c6a39d',
        '许可证、引用、版本与联系方式',
        '程序由谁以及如何开发、其开源许可证、如何引用、所用的第三方软件，以及如何联系作者。',
        """<p><b>YiSPM</b> {{VERSION}} — 一款用于 SPM 数据分析与处理的软件。</p><p><credit>YiSPM 的灵感来自举世闻名的 WSxM 软件（<a href='{{WSXM_URL}}'>{{WSXM_URL}}</a>）。</credit></p><p><b>作者：</b>{{AUTHOR}}（{{AUTHOR_AFFILIATION}}）<br><b>电子邮件：</b><a href='mailto:{{AUTHOR_EMAIL}}'>{{AUTHOR_EMAIL}}</a><br><b>源代码与更新：</b><a href='{{REPOSITORY_URL}}'>{{REPOSITORY_URL}}</a><br><b>DOI：</b><a href='{{DOI_URL}}'>{{DOI}}</a><br>{{COPYRIGHT}}</p><h3>许可证</h3><p>YiSPM 是<b>开源软件</b>，依据 <b>{{LICENSE_NAME}}</b> 授权。它是<i>自由软件</i>：您可以出于任何目的使用它、研究其工作原理、修改它并分享它，无论是否
修改。如果您将它或其修改版本分发给他人：</p>
<ul>
<li>它必须保持相同的许可证（GNU GPL 第 3 版或任何更高版本），并且必须同时提供其源代码
——修改后的版本不能变为闭源；</li>
<li>版权和许可证声明必须完整保留：LICENSE 文件、每个源文件顶部的声明，以及
<m>帮助 ▸ 关于</m>中显示的声明；</li>
<li>修改后的版本必须注明其经过修改以及修改的时间。</li>
</ul>
<p>作者保留程序的作者身份：载有作者姓名的版权声明保留在每个副本中，每个修改后的
版本都在其“关于”窗口中继续显示该声明。作者要求修改后的版本以其他名称分发，或
明确标明为本程序的修改版本。</p>
<p>本程序<b>“按原样”提供，不附带任何形式的担保</b>；在法律允许的范围内，作者对因使用本程序而产生的
任何损害概不负责。在依赖结果之前请先核实，尤其是在发表论文时。您分析的数据和得到的结果归您所有，可以自由发表。完整条款：
<m>帮助 ▸ 许可证与第三方声明</m>。</p>
<h3>引用本程序</h3>
<p>如果本程序对您发表的研究——论文、学位论文、报告、报告演示——有所帮助，请
引用该软件以示致谢（注明您所用的版本，可在<m>帮助 ▸ 关于</m>中查看）：</p>
<p style='margin-left:20px'><i>{{CITATION}}</i></p><p><credit>YiSPM 的灵感来自举世闻名的 WSxM 软件（<a href='{{WSXM_URL}}'>{{WSXM_URL}}</a>）。也请引用 WSxM 软件：</credit></p><p style='margin-left:20px'><credit><i>{{WSXM_CITATION}}</i>, DOI: <a href='https://doi.org/{{WSXM_DOI}}'>{{WSXM_DOI}}</a>.</credit></p>
<p>引用能让其他研究人员找到本程序，并支持其持续开发。程序启动时会显示同样的请求（<i>我接受</i>打开程序，<i>我拒绝</i>关闭程序），
并且始终显示在工作区的左下角。</p>
<h3>程序的开发方式</h3>
<p>YiSPM 的源代码是在作者的指导下，使用 Anthropic 的 AI 编程助手 Claude Code（模型 Claude Opus 5.5）编写的。软件的构想、设计和逻辑——它做什么、实现了哪些科学方法以及如何工作——均出自作者本人。</p>
<h3>第三方软件</h3>
<p>Python、Qt for Python (PySide6) 与 Qt、pyqtgraph、NumPy、SciPy、Matplotlib、h5py 及其依赖项不属于
本程序，仍受各自许可证约束（列于同一窗口中）。<m>帮助 ▸ 支持的文件格式</m>中的软件、仪器和公司名称
归其所有者所有，仅用于标识所读取的文件格式。</p>
<h3>版本</h3>
<p>版本号由两个数字组成，x.y（例如“1.0”）。<m>帮助 ▸ 关于</m>会显示版本号。</p>
<h3>建议、问题与错误报告</h3>
<p>非常欢迎——作者会阅读每一条消息：参见[[reference.feedback]]（<m>帮助 ▸ 反馈与错误报告</m>）。</p>
"""),
    'reference.feedback': (
        '0e941a9c64',
        '建议、问题与错误报告',
        '非常欢迎您的建议、问题和错误报告：如何发送，以及什么最有帮助。',
        """<p>非常欢迎<b>提出建议、问题和错误报告</b>，它们有助于让程序变得更好：作者会阅读每一条消息。请写信至 <a href='mailto:{{AUTHOR_EMAIL}}'>{{AUTHOR_EMAIL}}</a>，或使用<m>帮助 ▸ 反馈与错误报告</m>：它会打开您的电子邮件程序，并准备好一封待写的邮件——收件人为作者，附有待填写的提纲、程序的版本和您计算机的信息；若有文件未能打开，还附有其错误信息。</p>
<h3>错误报告</h3>
<ul>
<li>您做了什么（菜单项、设置）、预期的结果以及实际发生的情况；</li>
<li>能显示该问题的<b>数据文件</b>（如果可以分享）：无法打开或打开后数值错误的文件是最有用的报告——这样就能修正该格式的读取器；</li>
<li>窗口的屏幕截图，以及任何错误消息的文字（<k>Ctrl+C</k> 可复制消息窗口中的文字）；</li>
<li>版本和您的系统——<m>帮助 ▸ 反馈与错误报告</m>会为您写好（版本也显示在<m>帮助 ▸ 关于</m>中）。</li>
</ul>
<h3>建议</h3>
<p>您希望的工具、文件格式、分析或改进：请描述它，以及它将如何帮助您的工作。附上示例——文章中的图、文件或方法的参考文献——有助于把它做好。</p>
<h3>问题</h3>
<p>关于程序的使用、其工具或其背后的方法的任何问题。本手册可能已经有答案：试试它的搜索（<k>Ctrl+F</k>），以及[[reference.troubleshooting]]。</p>
<tip>错误报告和建议也可以公开发布在程序的 GitHub 页面上，其他人可以关注它们：<a href='{{REPOSITORY_URL}}/issues'>{{REPOSITORY_URL}}/issues</a>。</tip><note>如果没有打开电子邮件程序（例如使用网页邮箱时），<i>复制消息</i>会复制地址、主题和消息：请将它们粘贴到新邮件中。</note>"""),
}
