# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Simplified Chinese (简体中文): the pages of :mod:`yispm.gui.manual.ch_welcome`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'welcome': (
        'fcc81bdb7f',
        '欢迎使用 YiSPM',
        '用于读取、显示、处理和分析扫描探针显微镜数据的软件。',
        """
<p><b>YiSPM</b> 可读取多种仪器文件格式的扫描探针显微镜数据——<b>扫描隧道显微镜</b> (STM)、<b>扫描隧道谱</b> (STS) 和<b>原子力显微镜</b> (AFM)——并将其显示在可自由排列的窗口中，同时提供调平、滤波、测量、拟合和作图呈现的工具。所能读取的文件格式列表见 <m>帮助 ▸ 支持的文件格式</m>。</p>
<p><credit>YiSPM 的灵感来自享誉全球的 WSxM 软件 (<a href='{{WSXM_URL}}'>{{WSXM_URL}}</a>)。</credit></p>


<h3>功能概览</h3>
<ul>
<li><b>浏览和打开数据</b>：[[files.browser]]显示文件夹中每个文件的预览图（可按需先行调平），并在图像上标出谱的测量位置。</li>
<li><b>查看图像</b>（形貌、电流、dI/dV 图、AFM 通道）：可用 2D 或 3D 显示，调色板、色标、比例尺和坐标轴均可直接用于论文发表——参见[[windows.image]]和[[display]]。</li>
<li><b>处理图像</b>：平面、扫描线平整、滤波、傅里叶滤波、缩放、剖面、旋转、掩模与修复——参见[[process]]。</li>
<li><b>分析图像</b>：粗糙度、颗粒与岛、台面与台阶高度、相关——参见[[analysis]]。</li>
<li><b>处理谱</b>（I(V)、dI/dV、Z(V)、力曲线和频移曲线）：导数、归一化、偏压偏移与锁相校准、平均——参见[[curves]]。</li>
<li><b>探索网格谱和线谱</b>：每个偏压下的图、任意一点的谱、线切、瀑布图——参见[[windows.grid]]和[[windows.line]]。</li>
<li><b>拟合与建模</b>：线性、多项式、非线性及自定义函数；超导能隙；Kondo 共振；峰与基线——参见[[advanced]]。</li>
<li><b>高级谱成像</b>：栅压依赖 STS 与成像、准粒子干涉 (QPI)、Lawler–Fujita 漂移校正、几何相位分析、谱图、ncAFM 力反卷积和 KPFM。</li>
<li><b>分享结果</b>：将图片和矢量图复制到演示文稿，将数值复制到电子表格，保存图片、数据文件和整个会话——参见[[files.clipboard]]、[[files.save-as]]和[[files.sessions]]。</li>
</ul>

<tip>初次使用？请先阅读[[start]]：其中介绍主窗口，并通过三个简短示例——一幅图像、一条谱和一个网格谱——从打开文件一直演示到得到最终结果。</tip>

<p><b>YiSPM 是开源软件</b>（GNU 通用公共许可证 v3）：可出于任何目的自由使用、研究、修改和分享；分享的副本和修改版必须仍遵循同一许可证，并附带其源代码和作者的版权声明。如果它对您发表的研究有所帮助，请引用该软件，同时引用启发它的软件——参见[[reference.about]]。</p>

<p><b>欢迎您的反馈。</b>建议、问题和错误报告有助于让程序变得更好，作者会阅读每一条消息：<m>帮助 ▸ 反馈与错误报告</m>，或参见[[reference.feedback]]。</p>

<h3>目录</h3>
<contents/>
"""),
    'welcome.manual': (
        'ae4bac2ae2',
        '如何使用本手册',
        '索引、搜索、链接，以及如何阅读页面。',
        """
<p>本窗口即用户手册。试用所读内容时，它可保持打开，位于程序旁边（或程序后面）；可通过 <m>帮助 ▸ 用户手册</m> 或 <k>F1</k> 再次打开。</p>
<h3>查找页面</h3>
<ul>
<li><b>索引</b>（左侧）：各章以粗体显示，其下列出本章的页面。点击页面即可阅读；鼠标指向页面则显示一行摘要。</li>
<li><b>搜索</b>（索引上方，<k>Ctrl+F</k>）：输入一个或多个词——索引只保留含有<i>所有</i>这些词的页面，这些词在页面上以黄色高亮显示。<k>Enter</k> 打开找到的第一个页面，<k>Esc</k> 清除搜索。可以搜索工具名称（“平整”）、物理量（“台阶高度”）、菜单名称（“设置”）或窗口中的某个词（“饱和”）……</li>
<li><b>链接</b>（蓝色）跳转到其他页面；<b>后退</b> / <b>前进</b>（<k>Alt+Left</k> / <k>Alt+Right</k>）沿已阅读的页面返回或再次前进；<b>目录</b>跳转到第一页。</li>
<li><b>上一页</b> / <b>下一页</b>（<k>Ctrl+Page Up</k> / <k>Ctrl+Page Down</k>）按索引顺序翻页，因此手册可以像书一样从头读到尾。</li>
<li><b>A−</b> / <b>A+</b>（或 <k>Ctrl</k> + 鼠标滚轮）调整文字大小。窗口会记住其位置、文字大小和最后阅读的页面。</li>
</ul>
<h3>页面的结构</h3>
<p>关于某个工具的每一页都遵循相同的结构：</p>
<ol>
<li>标题下方一行<b>摘要</b>；</li>
<li><b>在哪里找到</b>：菜单项，以及工具栏按钮的图标和键盘快捷键——图标即您所用程序中的图标；</li>
<li>该工具的功能，以及带各项选项的分步<b>使用方法</b>；</li>
<li><b>工作原理</b>（灰色框）：其内部方法，写得足够详细，使您确切知道对数据做了什么——<b>所用数据</b>（哪些值、哪些像素或点、哪个通道）、明确写出公式的<b>计算</b>（符号见[[welcome.conventions]]），以及<b>结果</b>（显示或写出的内容，及其单位）；</li>
<li><b>示例</b>（绿色框；部分配有由程序自身函数基于合成数据生成的图片）、<b>提示</b>（蓝色）和<b>注意</b>（橙色：限制与易错之处）；</li>
<li><b>参见</b>，以及<b>在代码中</b>：该工具所在的程序文件（供从事程序本身开发的人员使用；见[[reference.code]]）。</li>
</ol>
<note>[[reference.menus]]和[[reference.toolbars]]这两页在每次显示时都由运行中的程序生成：它们列出每个菜单项和每个工具栏按钮及其图标、快捷键和说明，并将每一项链接到对其进行解释的页面。</note>
"""),
    'welcome.conventions': (
        '9fdb5d3705',
        '约定与用词',
        '菜单、按键和按钮的写法，以及手册中对窗口和数据所用的词。',
        """
<h3>书写约定</h3>
<table cellspacing="0" cellpadding="4">
<tr><td><m>处理 ▸ 平面 ▸ 全局平面</m></td><td>菜单项：先写菜单，再写各级子菜单，最后写菜单项</td></tr>
<tr><td><k>Ctrl+D</k></td><td>一个按键或组合键</td></tr>
<tr><td><i>创建窗口</i></td><td>窗口中的按钮、框或选项</td></tr>
<tr><td>图像工具栏 ▸ 平面</td><td>工具栏的按钮</td></tr>
</table>
<h3>用词</h3>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><b>工作区</b></td><td>主窗口中的灰色区域，容纳各数据窗口和数据浏览器。</td></tr>
<tr><td valign="top"><b>数据窗口</b></td><td>显示一个数据集的窗口：图像、曲线、网格谱或线谱、影片等（见[[windows]]）。</td></tr>
<tr><td valign="top"><b>活动窗口</b></td><td>最后点击的数据窗口（其标题栏高亮显示）。菜单和工具栏对它起作用。</td></tr>
<tr><td valign="top"><b>最后点击的绘图</b></td><td>一个窗口可包含多个绘图（例如网格谱的图和谱）：复制、保存和工具栏命令作用于最后点击的那一个。</td></tr>
<tr><td valign="top"><b>图</b></td><td>由数值构成的图像：扫描图像，或网格谱、线谱的图。
</td></tr>
<tr><td valign="top"><b>通道</b></td><td>文件中的一个被测信号（Z、电流、dI/dV、振幅、相位……），通常分正向和反向两个方向。</td></tr>
<tr><td valign="top"><b>扫描</b></td><td>谱测量过程中变化的量（偏压、Z、时间……）及其取值。</td></tr>
<tr><td valign="top"><b>按显示</b></td><td>已应用窗口处理（平面、滤波等）、取所显示通道和方向的数据——大多数工具所取的数据，见[[start.concepts]]。</td></tr>
<tr><td valign="top"><b>处理栏</b></td><td>每个数据窗口顶部的一行，按顺序列出对所显示数据已做的操作。</td></tr>
<tr><td valign="top"><b>新窗口</b> / <b>就地</b></td><td>有些工具将结果打开在新窗口中（第一个窗口保持不变），另一些则直接修改窗口本身（可用撤销恢复）。</td></tr>
</table>
<p>物理术语（dI/dV、设定值、锁相、布拉格峰、CDW……）在[[reference.glossary]]中解释。</p>
<h3>公式中使用的符号</h3>
<p><i>工作原理</i>框用以下符号写出计算过程：</p>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><i>z</i><sub>i,j</sub></td><td>按显示的图像中，第 <i>j</i> 条扫描线（0 … <i>N</i><sub>y</sub> − 1）上第 <i>i</i> 列（沿 X 方向，即快扫描方向，自左起 0 … <i>N</i><sub>x</sub> − 1）像素的值；<i>z</i>′ 为经工具处理后的值。除非公式另有说明，扫描线从图片顶部起计数。</td></tr>
<tr><td valign="top"><i>N</i><sub>x</sub>, <i>N</i><sub>y</sub>, <i>N</i></td><td>列数、行数，以及参与计算的<b>有数据</b>的像素（或点）数。</td></tr>
<tr><td valign="top">Δ<i>x</i>, Δ<i>y</i></td><td>像素沿 X 和 Y 方向的尺寸（扫描范围的宽度 / <i>N</i><sub>x</sub>，高度 / <i>N</i><sub>y</sub>）；<b>r</b> = (<i>x</i>, <i>y</i>) 为样品上的一个位置。</td></tr>
<tr><td valign="top"><i>x</i><sub>k</sub>, <i>y</i><sub>k</sub></td><td>曲线上的点，<i>k</i> = 0 … <i>n</i> − 1（<i>x</i>：扫描量——偏压 <i>V</i>、Z、时间、距离；<i>y</i>：取值——电流 <i>I</i>、<i>g</i> =
d<i>I</i>/d<i>V</i> 等）。</td></tr>
<tr><td valign="top">Σ, ⟨ ⟩</td><td>求和，以及对所取像素或点（即有数据者）的平均 ⟨<i>z</i>⟩ = (1/<i>N</i>) Σ <i>z</i>。</td></tr>
<tr><td valign="top">σ</td><td>标准差 σ = √(⟨<i>z</i>²⟩ − ⟨<i>z</i>⟩²)（除以 <i>N</i> 而非 <i>N</i> − 1，除非另有说明）。</td></tr>
<tr><td valign="top">med, MAD, σ̂</td><td>中位数；中位数绝对偏差 MAD = med |<i>z</i> − med <i>z</i>|；以及<b>稳健标准差</b> σ̂ = 1.4826 × MAD，对高斯噪声它等于 σ，但不会因尖峰、台阶或吸附物而偏大。</td></tr>
<tr><td valign="top">最小二乘</td><td>使模型 <i>f</i> 的参数 <i>p</i> 令 χ² = Σ
[<i>y</i><sub>k</sub> − <i>f</i>(<i>x</i><sub>k</sub>; <i>p</i>)]² 最小（如有说明则带权重 <i>w</i><sub>k</sub>：
Σ <i>w</i><sub>k</sub> [ … ]²）。</td></tr>
<tr><td valign="top"><i>F</i>(<b>k</b>), FFT</td><td>由快速傅里叶变换计算的离散傅里叶变换：<i>F</i>(<i>k</i><sub>u</sub>, <i>k</i><sub>v</sub>) = Σ<sub>i,j</sub> <i>z</i><sub>i,j</sub>
exp[−2πi (<i>u i</i>/<i>N</i><sub>x</sub> + <i>v j</i>/<i>N</i><sub>y</sub>)]，其中 <i>k</i><sub>u</sub> = <i>u</i>/(<i>N</i><sub>x</sub>Δ<i>x</i>)（单位为 1/波长；在 2π/波长的约定下需再乘以 2π）。</td></tr>
<tr><td valign="top">*, ⊗</td><td>卷积：(<i>f</i> * <i>g</i>)(<i>x</i>) = ∫ <i>f</i>(<i>x</i>′) <i>g</i>(<i>x</i> −
<i>x</i>′) d<i>x</i>′（对采样数据则为求和）。</td></tr>
<tr><td valign="top">无数据</td><td>没有数值的像素或点（扫描提前停止，或被掩模、被裁去的角落）：不计入任何求和、平均、中位数和拟合，在结果中也保持无数据。</td></tr>
</table>
"""),
}
