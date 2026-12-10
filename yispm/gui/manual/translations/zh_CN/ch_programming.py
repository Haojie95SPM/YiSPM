# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Simplified Chinese (简体中文): the pages of :mod:`yispm.gui.manual.ch_programming`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'programming': (
        '5498f80553',
        '编程接口',
        '用程序自身的工具绘制成流程图的例程——无需编写代码——可在一个或多个文件上运行。',
        """
<p><b>例程</b>是要在许多文件上运行的一系列程序工具：读取形貌、减去其平面、平整、保存图片并测量其粗糙度——对文件夹中的每个文件，
或对数据浏览器中选中的每个文件。它是<b>画出来的，而不是写出来的</b>：每个工具是一个<b>模块</b>，<b>连线</b>把数据从一个模块传到下一个模块。
这些模块就是程序自身的工具（与菜单和工具栏的处理相同），因此例程给出的结果与窗口中完全一致。</p>
<ul>
<li><m>编程接口 ▸ 例程编辑器</m>用于绘制、检查、保存和运行例程（[[programming.editor]]）。</li>
<li><m>编程接口 ▸ 打开例程</m>在编辑器中打开之前保存的例程。</li>
<li><m>编程接口 ▸ 运行例程</m>不打开编辑器，直接在其文件上运行已保存的例程（[[programming.run]]）。</li>
<li><m>编程接口 ▸ 示例例程</m>打开一个现成的例程作为起点。</li>
</ul>
<p>除了工具之外，例程还可以判断（<i>If</i>、比较）、重复（<i>For loop</i>、<i>While loop</i>、<i>For each</i>）、复用自身的一部分（<i>Subroutine</i>）、
在运行时询问数值（前面板）、用公式计算、跨文件汇总数值并报告其执行情况（探针）：[[programming.decisions]]、[[programming.loops]]、
[[programming.panel]]、[[programming.lists]]。</p>
<tip>例程只读取它所运行的文件：它生成的内容写入新文件（默认写入每个文件旁边的 <code>YiSPM results</code> 文件夹），绝不会覆盖所读取的文件。</tip>
"""),
    'programming.editor': (
        '287e3f7f36',
        '例程编辑器',
        '把模块拖到流程图上，将其输出连到输入，设置每个模块，保存例程。',
        """
<p><m>编程接口 ▸ 例程编辑器</m>打开编辑器：左侧是模块，中间是流程图，右侧是所选模块的设置，其下方是消息。</p>
<ol>
<li><b>添加模块</b>：把模块从左侧列表拖到流程图上（或双击它）。<i>查找模块</i>按名称或按模块的功能筛选列表。</li>
<li><b>连线</b>：在一个<b>输出</b>（模块右侧的圆形端口）上按下并拖到一个<b>输入</b>（另一个模块的左侧）。连线采用其中流动数据的颜色——
<b>File</b>、<b>Image</b>、<b>Curves</b>、<b>Grid</b>、<b>Values</b>（列表下方的图例）——不能接受该数据的输入会拒绝它，原因写在消息中。
一个输入只接受一条连线：新连线会替换旧连线。要<b>断开</b>，把连线的输入端拖开并在任意处松开。连线永远不会形成环路。</li>
<li><b>设置每个模块</b>：点击它；其设置显示在右侧（每次更改立即生效）。模块底部的一行显示其主要设置。</li>
<li><b>Check</b> 指出例程运行之前还缺少什么：一个 <b>Files</b> 模块、所有输入都已连线（有些输入是可选的）、一个输出模块。编辑器底部的一行也会提示。</li>
<li><b>运行</b>（<k>F5</k>）运行例程（[[programming.run]]）。</li>
</ol>
<p>拖动模块标题可移动模块；用框选（在流程图空白处拖动）可选择多个；<k>Delete</k> 删除所选的模块和连线（模块的连线随之删除）；
<k>Ctrl+D</k> 复制模块及其设置。<b>滚轮</b>以鼠标为中心缩放，<b>中键</b>平移；在触控板上（macOS、Linux）双指滑动平移，双指捏合或按住 <k>Ctrl</k> 双指滑动缩放；
<i>拟合</i>（<k>Ctrl+0</k>）显示整个流程图。
<b>Note</b> 模块在流程图上写注释（它不运行）。</p>
<p><i>New</i>、<i>打开...</i>、<i>保存</i>、<i>另存为...</i>（<k>Ctrl+N</k>、<k>Ctrl+O</k>、<k>Ctrl+S</k>、<k>Ctrl+Shift+S</k>）：
例程保存为 <code>.yiroutine</code> 文件（文本：模块、其设置、其位置和连线）。<i>示例</i>提供示例例程。关闭编辑器（或程序）时，会询问是否保存已更改的例程。</p>
<how>
<p><b>数据</b>：<b>File</b> 是一个路径；<b>Image</b> 是图像文件的一个通道（及其框架：尺寸、偏移、角度），经过其所经各模块的处理——
每个模块都把其处理写入图像的备注中；<b>Curves</b> 是文件中的曲线（所选的通道）；<b>Grid</b> 是网格谱或线谱的一个通道；
<b>Values</b> 是带名称和单位的数值（分析模块的测量结果）。<b>顺序</b>：每个模块都在连到它的模块之后运行（流程图的拓扑顺序）；
只有通向输出模块的模块才会运行。</p>
</how>
"""),
    'programming.run': (
        'b47706d5e0',
        '运行例程',
        '运行所用的文件、写出的内容、报告——以及示例例程。',
        """
<p><b>文件</b>：由 <b>Files</b> 模块选择——<i>Selected in the data browser</i>（按下运行时）、<i>These files</i>（在模块中列出：<i>Add files...</i>），
或 <i>Every file of a folder</i>（及其 <i>File mask</i>，例如 <code>*.sxm</code> 或 <code>*.sxm; *.dat</code>，可包含或不包含子文件夹）。
例程依次在这些文件上运行。其设置只显示所选方式需要的内容，并在<i>运行于</i>下列出当前会运行的文件：数据浏览器中选中的文件——
在那里选择其他文件时列表会随之更新——或文件夹中与掩码匹配的文件（手动列出的文件：在其自己的列表中）。文件夹中被忽略类型的文件
（初始为 JPEG 图片：[[files.representation|设置 ▸ 文件类型]]）会被略去——模块会显示略去的数量——除非掩码指明了该类型（例如 <code>*.jpg</code>）。</p>
<p><b>读取</b>：<i>Read image</i>、<i>Read curves</i> 和 <i>Read grid</i> 读取指定名称的通道（例如 Z、Current、dI/dV，或名称的一部分；
为空：第一个通道）——图像还要按所选的扫描方向。没有该通道的文件会在报告中注明，并继续处理下一个文件。</p>
<p><b>输出</b>：<i>Save picture</i>（PNG、TIFF、JPEG，使用某个调色板；颜色范围为稳健或完整）、<i>Save data</i>（程序自己的 <code>.yidata</code>：
可再次打开，处理记录在其备注中）、<i>Save as text</i>（图像为矩阵，曲线为列，网格为每行一条谱）、<i>Table of values</i>（每个文件一行，
所有文件处理完后写为 CSV）、<i>Write text file</i>（文本，每个文件一行——例如从文件名和文件头中读取的数值，用 Format text 组成一行——，
所有文件处理完后写出；可自定义第一行，例如列名；可选择追加到文件末尾）以及 <i>Show in a window</i>（最多所选的数量）。每个保存模块都有
<i>文件夹</i>（为空：每个文件旁边的 <code>YiSPM results</code>）和由 {file}（所读取的文件）、{name}、{channel} 和 {n}（文件在本次运行中的序号）
组成的<i>文件名</i>；同名文件会被替换。</p>
<p><b>运行</b>时显示进度条（<i>停止</i>在当前模块运行完后结束运行），然后显示报告：已处理的文件、失败的文件及原因（模块及其消息）、
写出的文件——<i>显示文件夹</i>打开第一个文件所在的文件夹。消息中保留该报告。<m>编程接口 ▸ 运行例程</m>以同样方式运行已保存的例程，
而不打开编辑器。</p>
<p><b>示例例程</b>（<m>编程接口 ▸ 示例例程</m>，或编辑器中的<i>示例</i>）：
<i>调平并保存图片</i>（平面、平整，每幅图像一张图片）、<i>所有图像的粗糙度表</i>（每个文件的 Sq、Sa、… 表）、<i>2D FFT of every image</i>
（保存图像及其变换）、<i>每个网格的平均谱</i>（平滑后保存为文本）、<i>平滑并微分谱</i>（保存导数，以及曲线最大值、最小值和积分的表）、
<i>仅保存平坦图像(If)</i>（一个判断：粗糙的图像在消息中列出）、<i>所有图像的平均(跨文件)</i>、<i>平滑三次(For 循环)</i>
（一个循环，其中有探针）、<i>粗糙度随文件编号变化</i>（每个文件的一个数值作为曲线）以及<i>网格的图导出为
GIF 动画</i>、<i>每条谱的超导能隙拟合</i>（批量能隙拟合——见下文）和<i>文件名和文件头导出为文本文件</i>
（写在每个文件名中的温度、从其文件头读取的偏压，在文本文件中每个文件一行；其 Bias 和 Set point 元数据放入表格——见 [[programming.panel]]），
另有四个使用文件名和文件头的例程：<i>按文件名及其文件头命名图片</i>（样品——文件名在“_”之前的第一部分——、文件名中的温度和文件头中的偏压
共同命名每张图片：<code>TaSSe_340mK_900 mV.png</code>）、<i>仅低于 1 K 的文件(温度在文件名中)</i>（Number in text 取 K 单位、Compare、Not、
<i>Skip file if</i>：其他文件——4.2K，或文件名中没有温度——被跳过，报告会说明原因；判断在最前面，因此被跳过的文件根本不会被读取）、
<i>所有文件的文件头数值表</i>（Header value 读取 Bias 和 Setpoint，以及文件名中的温度：Make values → Table of values）和<i>在文件头中查找行</i>
（Header lines → Find in list：文件头中含有某个词——初始为 Lock-in——的文件连同找到的行写入文本文件；其他文件在消息中列出）。
每个示例初始时都在数据浏览器中选中的文件上运行：请按需修改其模块——例如要查找的词、单位、限值。</p>
<example title="批量超导能隙拟合">编程接口 ▸ 示例例程 ▸ 每条谱的超导能隙拟合：<b>Files</b>（数据浏览器中选中的谱）→ <b>Read curves</b> →
<b>Superconducting gap fit</b>（Dynes，4.2 K，初始值 Δ = 1 meV；Γ = 0.05 meV：点击它可选择模型、温度、针尖、背景、范围、其他初始值或固定参数）——
然后有三路输出：<b>Table of values</b>（每个文件的 Δ、Γ、G0… 及其误差、R²：一个 CSV）、<b>Save as text</b>（每个文件的拟合曲线）以及
<b>Get a value</b>（Δ）→ <b>Probe</b>（运行过程中把每个 Δ 写入消息）→ <b>Collect across files</b> → <b>List to curve</b> →
<b>Save as text</b> 和 <b>Show in a window</b>（所有文件处理完后，Δ 随文件编号的变化）。选中谱，设置拟合，运行（或先 Test on the first file）。
</example>
<p><i>Test on the first file</i>（<k>Shift+F5</k>）只在第一个文件上运行例程：配合探针，可在对数百个文件运行之前查看每个模块的输出。</p>
"""),
    'programming.decisions': (
        'df4ab311e6',
        '判断与错误',
        'If、Select、Merge branches、比较、Default on error、Skip file if、Stop run if。',
        """
<p>例程可以对每个文件决定要做什么：</p>
<ul>
<li><b>If</b>：其 <i>Condition</i>（布尔值：红色端口）把其 <i>Data</i> 送往 <i>True</i> 或 <i>False</i> 输出；连在另一个输出之后的模块
对该文件<b>不会运行</b>（不保存任何内容，也不计入统计）。<b>Merge branches</b> 把两个分支重新合并：传递实际运行的那一支。
<b>Select</b> 按条件给出 A 或 B（两者都会计算）。</li>
<li>条件由 <b>Compare</b>（A &gt; B、≥、&lt;、≤、=、≠——未连线时输入 B，也可比较文本）、<b>In range</b>、<b>Text matches</b>
（包含、以…开头、通配符、正则表达式：例如文件名）生成，并用 <b>And / Or</b> 和 <b>Not</b> 组合；<b>Yes / no</b> 是一个常量。</li>
<li><b>Skip file if</b>：条件为真时略去该文件（报告为跳过，而不是失败）；<b>Stop run if</b>：在该文件之后结束运行。</li>
<li><b>错误</b>：无法在某个文件上运行的模块（没有网格的文件、失败的拟合…）会沿其连线传递错误而不是结果；错误到达输出模块时，
报告该文件失败及其消息，然后继续处理下一个文件。<b>Default on error</b> 可捕获错误：若 <i>Data</i> 能生成则传递它，否则传递其
<i>Fallback</i>（可选择把错误写入消息）——该文件继续处理。</li>
</ul>
<example title="仅保存平坦的图像">Read image → Plane → Roughness → Get a value（RMS）→ Compare（&lt; 0.2 nm）→ 作为某个 If 的条件，
该 If 的 Data 为调平后的图像；其 True 输出连到 Save picture。粗糙的图像不会被保存（False 分支上的 Format text 和 Message 会说明是哪些）。</example>
"""),
    'programming.loops': (
        'fa383220d8',
        '循环与子程序',
        'For loop、While loop、For each、Subroutine：各有自己的流程图，数值从一次迭代传到下一次。',
        """
<p><b>For loop</b>、<b>While loop</b>、<b>For each</b> 和 <b>Subroutine</b> 是带有自己流程图的模块（外围有虚线框）：<b>双击</b>其中之一
（或在其设置中点击<i>编辑其流程图…</i>），在打开的窗口中用同样的模块画出它要做的事；<i>OK</i> 保留结果。循环中可以再嵌套循环。</p>
<ul>
<li>在循环的流程图中，<b>Loop iteration</b> 给出从上一次迭代传来的 <i>Value</i>——第一次时为连到循环 <i>Start</i> 的值——、
<i>Item</i>（For each）、<i>Extra</i>（连到循环上，每次都相同）以及 <i>Index</i>（第一次为 0）。<b>Loop next</b> 接收供下一次迭代使用的
<i>Value</i>、要 <i>Collect</i> 的结果以及 <i>Continue</i>（为假：循环停止）。</li>
<li>从循环输出的有 <i>Last</i>（最后一次迭代后的值）、<i>All</i>（收集到的内容，每次迭代一项：一个列表）和 <i>Iterations</i>。</li>
<li><b>For loop</b>：执行 <i>Count</i> 次（连线或输入）；<i>Continue</i> 为假时提前停止。<b>While loop</b>：只要 <i>Continue</i> 为真就反复执行
（给它连一个条件；<i>At most</i> 用于停止永不结束的循环，并报告为错误）。<b>For each</b>：对其 <i>List</i> 中的每一项执行一次。</li>
<li><b>Subroutine</b>：<i>In 1–3</i> 进入其流程图（其 <b>Subroutine inputs</b> 模块），<i>Out 1–2</i> 从中输出（其 <b>Subroutine outputs</b> 模块）——
把例程的一部分当作一个模块使用。<i>保存流程图…</i>将其保存到文件中；<i>加载流程图…</i>把它放入另一个例程。</li>
<li>循环中的保存模块每次迭代写一次：文件名中的 {i} 为迭代序号（1、2、3…）。</li>
</ul>
<example title="平滑到足够平坦为止">一个 While loop：Loop iteration 的 Value → Gaussian smooth → Loop next 的 Value；
平滑后的图像 → Roughness → Get a value（RMS）→ Compare（&gt; 0.1 nm）→ Continue。其 Last：恰好平滑到足够程度的图像。</example>
<how>
<p>循环每次迭代运行一次其流程图，其中各模块按连线顺序运行；<i>Loop next</i> 的值在下一次迭代时成为 <i>Loop iteration</i> 的值（移位寄存器）。
其中出现错误会使循环失败（错误继续向后传递）。</p>
</how>
"""),
    'programming.panel': (
        'b0dfad39dd',
        '前面板、数值、文本与探针',
        '运行时询问的数值、常量、算术、公式、文本、数据的信息、探针。',
        """
<ul>
<li><b>前面板</b>：<b>Number</b>、<b>Text</b>、<b>Yes / no</b>、<b>Choice</b> 或 <b>Folder control</b> 是在按下运行时询问的数值
（一个窗口列出它们及其标签）：例如阈值、结果文件夹（把它连到保存模块的 <i>Folder</i> 输入；连到 <i>Name</i> 的文本用于命名文件）。</li>
<li><b>数值</b>：<b>Number</b>（常量）、<b>Arithmetic</b>（+ − × ÷ ^、较小者、较大者、余数…；未连线时输入 B）、<b>Function</b>
（|A|、√、exp、ln、sin…、取整）、关于 a、b、c、d 的 <b>Formula</b>（例如 <code>sqrt(a^2 + b^2) / c</code>）、<b>Get a value</b>
（分析结果中的某个值，例如 RMS）、<b>Make values</b> 和 <b>Merge values</b>（用于表格）。</li>
<li><b>Image formula</b>：由 A（以及 B、c、d，和像素位置 x、y）逐像素生成新图像，例如 <code>log10(abs(A))</code>、<code>A - 0.5*B</code>、
<code>where(A &gt; c, A, c)</code>；<b>Curve formula</b>：由 x 和 y 计算每条曲线的 y，例如 <code>y / max(y)</code>。公式支持 + − * / ^、比较、and、or、not、
<code>x if c else y</code>，函数 sqrt、exp、ln、log10、log2、sin、cos、tan、asin、acos、atan、atan2、sinh、cosh、tanh、abs、sign、floor、ceil、
round、hypot、clip、where、isnan、pow、min、max、mean、median、std、sum，以及 pi、e；公式由程序自己解析，绝不会作为代码执行。</li>
<li><b>文本</b>：常量、<b>Join texts</b>、<b>Format text</b>（字段 {a} {b} {c}、{file}、{n}、{i}；数值按要求格式化：{a:.3g}）、<b>Text matches</b>、
<b>Number to text</b>（带单位：5.16 nm）、<b>Text to number</b>；以及用于拆分文本——例如文件名的各部分——的模块：<b>Split text</b>
（在“_”之类的分隔符处、按行、按词，或在正则表达式处拆分：得到列表）、<b>Part of a text</b>（“TaSSe_240206_340mK_127”在“_”处的第 2 部分是“340mK”；
0 为第一部分，−1 为最后一部分）、<b>Scan text</b>（反向读取模板，与 Format text 相反：<code>{a}_{b}_{c}mK_{d}</code> 给出 a = TaSSe、b = 240206、
c = 340、d = 127；* 略去一部分）、<b>Match pattern</b>（正则表达式：匹配内容、其分组、之前和之后的内容——例如 <code>(\\d+)mK</code>）、
<b>Number in text</b>（文本中带单位的数字：第一个、第二个…最后一个，或带某个单位的那个——“K”无论位置都能找到 340mK = 0.34 K，“V”找到 500mV；
词中的数字，如 Au111，不算；1T-TaSSe 中含有“1T”，即一特斯拉，因此请指定所需的单位）、<b>Text subset</b>（从某个字符开始取若干个）、
<b>Replace text</b>、<b>Change text</b>（大写或小写、首字母大写、去掉空格）和 <b>Text length</b>。找不到的内容（某个模式、某个数字）不算错误：
其 <i>Found</i> 输出会说明，可供 <i>If</i> 使用。</li>
<li><b>信息</b>：文件的信息（不带和带扩展名的文件名、文件夹、仅文件夹名称、完整路径、扩展名、大小、最后修改时间、在本次运行中的序号）、
图像的信息（像素、尺寸、通道、单位）、曲线的信息、网格的信息；<b>Metadata value</b>（例如文件头中的 Bias、Setpoint、Temperature：一个数值和一个文本——
取自所读取的数据，或取自从 Files 连来的文件本身）；<b>All metadata</b>（文件头和信息中的所有条目，或名称中含有所输入的某个词的条目，例如
<code>Bias; Set point</code>：其名称和值作为列表，其中的数字作为供 <i>Table of values</i> 使用的数值，全部内容作为一个文本）；<b>Header lines</b>
（文件开头的文本，即其文件头，逐行给出：直到数据开始处，或者自定义的文本）以及 <b>Header value</b>（文件头中含有某个名称的那一行，例如
<code>Bias</code> 或 <code>Scan&gt;pixels</code>，以及其后的值——在同一行，或当名称单独一行时（如 <code>:BIAS:</code>）在下一行——
作为文本和数值）。Header lines 和 Header value 读取以文本形式写成的文件头；程序能读取但不是文本的文件头（例如二进制文件头）在
Metadata value 和 All metadata 中——可用它们作判断，或写入表格。</li>
<li><b>探针</b>：<b>Probe</b> 对每个文件和每次迭代，把其连线上流动的内容写入消息（数值、文本、图像的像素和范围、错误、未执行的分支），
并将其传递下去；<b>Message</b> 写出一段文本。</li>
</ul>
"""),
    'programming.lists': (
        '6d7c5789c6',
        '列表与跨文件数值',
        '范围、文件的通道、网格的图、列表工具、Collect across files。',
        """
<p><b>列表</b>（双线连线）包含多个项：数字、图像，任何内容。<b>Range</b>（起点、终点、步长）、<b>List of numbers</b>（输入）、
<b>Channels of a file</b>（其图像通道：例如影片的各帧、正向和反向）和 <b>Maps of a grid</b> 生成列表；<b>Count</b>、<b>Item of a list</b>
（0 为第一项，−1 为最后一项）、<b>Append</b>、<b>Join lists</b>、<b>Reverse list</b>、<b>Find in list</b>（第一个包含某个模式、以某个模式开头…
的项——例如文件头中含有“Bias”的行——及其索引）、<b>Average images</b>（平均值或中值，可选择对齐）、
<b>Statistics of a list</b> 和 <b>List to curve</b> 使用列表；<b>For each</b> 对每一项运行一个流程图；<b>Save
animated GIF</b> 和 <b>Save movie</b> 写出图像列表。</p>
<p><b>Collect across files</b> 把从每个文件收到的内容汇总成一个列表：其后的模块<b>只运行一次，在所有文件处理完之后</b>——
例如所有图像的平均、每个文件的粗糙度随其编号的变化（List to curve，然后 Save as text 或 Show in a window）。这些模块只能使用来自
collect 之后的内容（或常量）：否则 Check 会提示。</p>
"""),
    'programming.fits': (
        '2d4dc9a3c5',
        '带初始值的拟合',
        '非线性拟合、力-距离拟合、自定义拟合、超导能隙拟合和近藤拟合作为模块。',
        """
<p><m>高级处理 ▸ 拟合</m>、<m>超导能隙</m>和 <m>Kondo 共振</m>中的拟合也是模块（Fitting &amp; peaks）：<b>Nonlinear curve fit</b>
（其函数库中的某个函数：Gauss、Lorentz、Voigt、指数、Boltzmann、Lennard-Jones、Morse…）、<b>Force-distance fit</b>
（范德华、静电、Hertz、DMT、Sneddon、薄膜…）、<b>Custom defined fit</b>（输入关于 x 的公式：其中其他名称均为参数）、<b>Superconducting
gap fit</b>（BCS、Dynes、各向异性、d 波、双能隙、McMillan、拆对…，包括温度、锁相展宽、针尖和背景）以及 <b>Kondo resonance fit</b>
（Fano、Frota、Lorentz、劈裂）。</p>
<ul>
<li><b>初始值</b>：<code>name = value</code> 形式的数对，用 <code>;</code> 分隔（或各占一行），数值可带单位——例如
<code>Δ = 1.2 meV; Γ = 0.05 meV</code>、<code>xc = 20 mV; w = 5 mV</code>。未给出的参数由曲线求得，与拟合窗口中<i>初始化</i>的做法相同。
模块下方的一行（以及函数列表）显示每个函数的参数；希腊字母名称可用字母拼写输入（Delta、Gamma、nu、alpha…）。</li>
<li><b>固定</b>：同样的数对，这些参数保持其数值不变（例如 Hertz 拟合时 <code>ν = 0.3; R = 20 nm</code>）。拟合窗口初始时固定的参数保持固定
（例如能隙拟合的 T 固定在所设温度，V0 固定为 0），除非在 <b>Free</b> 中列出。</li>
<li><b>从</b> / <b>To</b>：拟合的范围（带单位；为空：整条曲线）；<b>Curves fitted</b>：第一条曲线或所有曲线；<b>Iterations at most</b>。
能隙和近藤拟合：<i>拟合直至收敛</i>或<i>最佳拟合</i>（尝试多种范围、初始值和背景，保留最佳结果），与其窗口相同。</li>
<li>输出：<b>Values</b>——每个参数及其误差（采用其单位：偏压为 V 时能量为 eV）、R²、约化 χ² 和拟合的点数（所有曲线时：每个名称前加上曲线名）——
可用于表格、判断（Compare）或跨文件作图；<b>Curves</b>——范围内的拟合曲线，用于保存或显示。</li>
</ul>
<example title="由许多谱得到能隙图">Files（文件夹中的所有谱）→ Read curves → Superconducting gap fit（Dynes，1.3 K，初始值 Δ = 1 meV）→
Table of values：每个文件的 Δ、Γ 及其误差都在一个 CSV 中；再用 Get a value（Δ）、Collect across files 和 List to curve，得到 Δ 随文件编号的变化。</example>
<p>无法在某个文件上完成的拟合（曲线与模型不符）即为该文件的错误：<i>Default on error</i> 可捕获它，否则报告该文件失败，并继续处理下一个文件。</p>
"""),
    'programming.blocks': (
        'bc9e5a12d7',
        '模块',
        '例程编辑器中的所有模块：输入什么、输出什么、做什么。',
        """<p>按类别列出的模块（在编辑器中：把鼠标停在模块上，或点击它，即可查看其设置）。</p>
<table cellspacing="0" cellpadding="4">
<tr><th align="left">模块</th><th align="left">输入 → 输出</th><th align="left">功能</th></tr>
<tr><td colspan="3"><b>输入 (Inputs)</b></td></tr>
<tr><td valign="top">Files</td><td valign="top">— → File</td><td>例程依次运行的文件：按下运行时数据浏览器中选中的文件、在此列出的文件，或文件夹中的所有文件（其掩码，可选择包含子文件夹）。</td></tr>
<tr><td valign="top">Read image</td><td valign="top">File → Image</td><td>文件中的图像：指定名称的通道（例如 Z、Current），按所选扫描方向。</td></tr>
<tr><td valign="top">Read curves</td><td valign="top">File → Curves</td><td>文件中的曲线（谱）：指定名称的通道，或全部通道。</td></tr>
<tr><td valign="top">Read grid</td><td valign="top">File → Grid</td><td>文件中的网格谱（或线谱）：指定名称的通道。</td></tr>
<tr><td colspan="3"><b>前面板 (Front panel)</b></td></tr>
<tr><td valign="top">Number control</td><td valign="top">— → Number</td><td>按下运行时询问的一个数值（其标签和数值显示在前面板上）。</td></tr>
<tr><td valign="top">Text control</td><td valign="top">— → Text</td><td>按下运行时询问的一段文本。</td></tr>
<tr><td valign="top">Yes / no control</td><td valign="top">— → Boolean</td><td>按下运行时询问的是 / 否。</td></tr>
<tr><td valign="top">Choice control</td><td valign="top">— → Text</td><td>按下运行时从选项列表（输入：a; b; c）中选择其一：得到一段文本。</td></tr>
<tr><td valign="top">Folder control</td><td valign="top">— → Text</td><td>按下运行时询问的文件夹：把它连到保存模块的 Folder 输入。</td></tr>
<tr><td colspan="3"><b>结构 (Structures)</b></td></tr>
<tr><td valign="top">For loop</td><td valign="top">Anything, Anything, Number → Anything, List, Number</td><td>其流程图运行 Count 次（双击可绘制）：数值从一次迭代传到下一次（从 Start 开始），Extra 每次相同，每次迭代的 Collect 汇总到 All。</td></tr>
<tr><td valign="top">While loop</td><td valign="top">Anything, Anything → Anything, List, Number</td><td>只要其 Continue 为真，就反复运行其流程图（双击可绘制）；数值从一次迭代传到下一次，每次的 Collect 汇总到 All。</td></tr>
<tr><td valign="top">For each</td><td valign="top">List, Anything, Anything → Anything, List, Number</td><td>对列表中的每一项运行其流程图（双击可绘制）：该项及其索引，数值从一项传到下一项，每次的 Collect 汇总到 All。</td></tr>
<tr><td valign="top">Subroutine</td><td valign="top">Anything, Anything, Anything → Anything, Anything</td><td>作为一个模块使用的独立流程图（双击可绘制；保存后可在其他例程中使用）：In 1–3 输入其中，Out 1–2 从中输出。</td></tr>
<tr><td colspan="3"><b>循环体 (Loop body)</b></td></tr>
<tr><td valign="top">Loop iteration</td><td valign="top">— → Anything, Anything, Anything, Number</td><td>在循环的流程图中：从上一次迭代传来的数值（第一次为 Start）、当前项（For each）、Extra，以及迭代的索引（第一次为 0）。</td></tr>
<tr><td valign="top">Loop next</td><td valign="top">Anything, Anything, Boolean → —</td><td>在循环的流程图中：供下一次迭代使用的数值（最后一次的值从循环输出）、要收集的结果（All：每次迭代一项）以及 Continue（为假：循环停止）。</td></tr>
<tr><td colspan="3"><b>子程序体 (Subroutine body)</b></td></tr>
<tr><td valign="top">Subroutine inputs</td><td valign="top">— → Anything, Anything, Anything</td><td>在子程序的流程图中：输入其中的内容。</td></tr>
<tr><td valign="top">Subroutine outputs</td><td valign="top">Anything, Anything → —</td><td>在子程序的流程图中：从中输出的内容。</td></tr>
<tr><td colspan="3"><b>判断 (Decisions)</b></td></tr>
<tr><td valign="top">If</td><td valign="top">Boolean, Anything → Anything, Anything</td><td>数据按条件进入 True 或 False 分支：另一分支的模块（对该文件）不运行。Merge branches 把两支重新合并。</td></tr>
<tr><td valign="top">Select</td><td valign="top">Boolean, Anything, Anything → Anything</td><td>条件为真时取 A，否则取 B（两者都会计算）。</td></tr>
<tr><td valign="top">Merge branches</td><td valign="top">Anything, Anything → Anything</td><td>A 和 B 中实际运行的那一个（If 的两个分支重新合并）。</td></tr>
<tr><td valign="top">Compare</td><td valign="top">Number or Text, Number or Text → Boolean</td><td>比较两个数（或文本）：A &gt; B、A ≥ B、A = B…</td></tr>
<tr><td valign="top">In range</td><td valign="top">Number, Number, Number → Boolean</td><td>X 是否位于 Low 和 High 之间。</td></tr>
<tr><td valign="top">And / Or</td><td valign="top">Boolean, Boolean → Boolean</td><td>A 且 B、A 或 B、仅其一…</td></tr>
<tr><td valign="top">Not</td><td valign="top">Boolean → Boolean</td><td>真变为假，假变为真。</td></tr>
<tr><td valign="top">Yes / no</td><td valign="top">— → Boolean</td><td>一个常量：真或假。</td></tr>
<tr><td valign="top">Default on error</td><td valign="top">Anything, Anything → Anything</td><td>若之前的模块能生成数据则取该数据，否则取 Fallback（错误被捕获：文件继续处理）。</td></tr>
<tr><td valign="top">Skip file if</td><td valign="top">Boolean → —</td><td>条件为真时略去该文件（不算失败）。</td></tr>
<tr><td valign="top">Stop run if</td><td valign="top">Boolean → —</td><td>条件为真时，在该文件之后结束运行。</td></tr>
<tr><td colspan="3"><b>数值 (Numbers)</b></td></tr>
<tr><td valign="top">Number</td><td valign="top">— → Number</td><td>一个常数。</td></tr>
<tr><td valign="top">Arithmetic</td><td valign="top">Number, Number → Number</td><td>A + B、A − B、A × B、A ÷ B、A ^ B、较小者、较大者…</td></tr>
<tr><td valign="top">Function</td><td valign="top">Number → Number</td><td>|A|、−A、√A、A²、1/A、exp、ln、log₁₀、sin、cos、tan、取整…</td></tr>
<tr><td valign="top">Formula</td><td valign="top">Number, Number, Number, Number → Number</td><td>关于 a、b、c、d 的公式（例如 sqrt(a^2 + b^2) / c、a if a &gt; 0 else -a）：+ − * / ^、比较、and / or / not、函数（sqrt、exp、ln、log10、sin、cos、atan2、min、max、round…）、pi、e。</td></tr>
<tr><td valign="top">Get a value</td><td valign="top">Values → Number</td><td>某个结果值（例如 Roughness 的“RMS”），作为数值。</td></tr>
<tr><td valign="top">Make values</td><td valign="top">Number, Number, Number, Number → Values</td><td>最多四个数，作为带名称的数值（用于表格）。</td></tr>
<tr><td valign="top">Merge values</td><td valign="top">Values, Values → Values</td><td>A 和 B 的数值合在一起。</td></tr>
<tr><td colspan="3"><b>文本 (Text)</b></td></tr>
<tr><td valign="top">Text</td><td valign="top">— → Text</td><td>一段常量文本。</td></tr>
<tr><td valign="top">Join texts</td><td valign="top">Anything, Anything → Text</td><td>把 A 和 B 连接起来（可加分隔符）。</td></tr>
<tr><td valign="top">Format text</td><td valign="top">Anything, Anything, Anything → Text</td><td>带字段的文本：{a} {b} {c}（连线输入）、{file}、{n}（文件序号）、{i}（迭代序号）；数值按要求格式化：{a:.3g}、{b:.2f}。</td></tr>
<tr><td valign="top">Text matches</td><td valign="top">Text → Boolean</td><td>文本是否包含、以…开头、以…结尾…某个模式（例如含有“dIdV”的文件名）。</td></tr>
<tr><td valign="top">Number to text</td><td valign="top">Number → Text</td><td>把数值写成文本（带单位和前缀：5.16 nm）。</td></tr>
<tr><td valign="top">Text to number</td><td valign="top">Text → Number</td><td>把文本读作数值（“5 nm” → 5e-9）。</td></tr>
<tr><td valign="top">Split text</td><td valign="top">Text → List, Number</td><td>把文本切分为文本列表：在分隔符处（例如文件名在“_”处的各部分）、按行（文件头）、按词，或在正则表达式处。</td></tr>
<tr><td valign="top">Part of a text</td><td valign="top">Text, Number → Text, Number</td><td>在分隔符处切分后文本的某一部分（0 为第一部分，−1 为最后一部分）：例如“TaSSe_240206_340mK_127”在“_”处的第 2 部分是“340mK”。</td></tr>
<tr><td valign="top">Scan text</td><td valign="top">Text → Text, Text, Text, Text, Boolean</td><td>用模板读取文本（与 Format text 相反）：{a} {b} {c} {d} 取该处的内容，* 略去一部分，其余部分必须与所写完全一致——例如对“TaSSe_240206_340mK_127”使用 {a}_{b}_{c}mK_{d}：a = TaSSe、b = 240206、c = 340、d = 127。Found：文本符合该模板。</td></tr>
<tr><td valign="top">Match pattern</td><td valign="top">Text → Boolean, Text, Text, Text, Text, Text, Text</td><td>正则表达式在文本中的第一个匹配：匹配内容、其分组 ( … )、之前和之后的内容；Found：存在匹配（例如 (\\d+)mK 找到 340mK，分组 1：340）。</td></tr>
<tr><td valign="top">Number in text</td><td valign="top">Text → Number, Number, Text, Text, Boolean, List</td><td>文本中带单位和前缀的数字：第一个 (0)、第二个 (1)… 最后一个 (−1)，或带某个单位的那个——“K”找到 340mK（0.34 K），“V”找到 500mV；Number 为 SI 单位，Value 为原样；Found：存在该数字；All：文本中的所有数字（SI）。</td></tr>
<tr><td valign="top">Text subset</td><td valign="top">Text → Text</td><td>按位置取文本的一部分：从某个字符开始（0 为第一个；−3：从末尾倒数第三个），取若干个字符（0：直到末尾）。</td></tr>
<tr><td valign="top">Replace text</td><td valign="top">Text → Text, Number</td><td>把文本的一部分替换为另一部分（全部替换或只替换第一个）：例如把“_”换成空格，把“.sxm”换成空；可选择使用正则表达式。Count：替换次数。</td></tr>
<tr><td valign="top">Change text</td><td valign="top">Text → Text</td><td>把文本转为大写或小写、首字母大写，去掉两端或所有的空格。</td></tr>
<tr><td valign="top">Text length</td><td valign="top">Text → Number</td><td>文本的字符数。</td></tr>
<tr><td colspan="3"><b>列表 (Lists)</b></td></tr>
<tr><td valign="top">Range</td><td valign="top">Number, Number, Number → List</td><td>从 Start 到 Stop、步长为 Step 的数（例如 0, 0.5 … 5）。</td></tr>
<tr><td valign="top">List of numbers</td><td valign="top">— → List</td><td>输入的数（1, 2, 5 或 10 mV; 20 mV…）。</td></tr>
<tr><td valign="top">Channels of a file</td><td valign="top">File → List</td><td>文件的所有图像通道（按名称、按方向）作为图像列表（例如影片的各帧）。</td></tr>
<tr><td valign="top">Maps of a grid</td><td valign="top">Grid → List</td><td>网格的各幅图（每个扫描值一幅）作为图像列表。</td></tr>
<tr><td valign="top">Count</td><td valign="top">List → Number</td><td>列表中的项数。</td></tr>
<tr><td valign="top">Item of a list</td><td valign="top">List, Number → Anything</td><td>某个索引处的项（0 为第一项，−1 为最后一项）。</td></tr>
<tr><td valign="top">Append</td><td valign="top">List, Anything → List</td><td>在末尾添加该项后的列表（无列表时：只含一项的列表）。</td></tr>
<tr><td valign="top">Join lists</td><td valign="top">List, List → List</td><td>先是 A 的各项，然后是 B 的各项。</td></tr>
<tr><td valign="top">Reverse list</td><td valign="top">List → List</td><td>顺序颠倒的各项。</td></tr>
<tr><td valign="top">Average images</td><td valign="top">List → Image</td><td>列表中的图像逐像素平均（平均值或中值），可选择先对齐。</td></tr>
<tr><td valign="top">Statistics of a list</td><td valign="top">List → Values</td><td>数值列表的个数、平均值、标准差、最小值、最大值、中值和总和。</td></tr>
<tr><td valign="top">List to curve</td><td valign="top">List, List → Curves</td><td>把数值列表（Y；X 可选，否则为 1, 2, 3…）作为曲线——例如每个文件的某个数值随其编号的变化。</td></tr>
<tr><td valign="top">Collect across files</td><td valign="top">Anything → List</td><td>把从每个文件收到的内容汇总成一个列表：其后的模块只运行一次，在所有文件处理完之后（例如所有图像的平均、某个数值随文件编号的变化）。</td></tr>
<tr><td valign="top">Find in list</td><td valign="top">List → Anything, Number, Boolean</td><td>列表中第一个包含、以…开头…某个模式的项（例如文件头中含有“Bias”的行）及其索引；Found：存在该项（否则索引为 −1）。</td></tr>
<tr><td colspan="3"><b>信息 (Information)</b></td></tr>
<tr><td valign="top">File information</td><td valign="top">File → Text, Text, Text, Number, Number, Text, Text, Text, Text</td><td>文件的名称（不含扩展名）、文件夹、扩展名、大小（字节）、在本次运行中的序号、完整名称（含扩展名）、仅文件夹名称、完整路径以及最后修改时间（2026-11-30 14:15:00）——其各部分可用 Part of a text、Scan text、Number in text 提取。</td></tr>
<tr><td valign="top">Image information</td><td valign="top">Image → Number, Number, Number, Number, Text, Text</td><td>图像的像素、尺寸、通道和单位。</td></tr>
<tr><td valign="top">Curves information</td><td valign="top">Curves → Number, Number, Number, Number</td><td>曲线的条数、点数及其 X 范围。</td></tr>
<tr><td valign="top">Grid information</td><td valign="top">Grid → Number, Number, Number, Number, Number</td><td>网格的点数和扫描。</td></tr>
<tr><td valign="top">Metadata value</td><td valign="top">Image or Curves or Grid or File → Number, Text</td><td>文件头或文件信息中的某个值（例如 Bias、Setpoint、Temperature、Date）：作为数值（SI）和文本——取自所读取的数据，或直接取自 Files 模块给出的文件。</td></tr>
<tr><td valign="top">Header lines</td><td valign="top">File → List, Text, Number</td><td>文件开头的文本——即其文件头——逐行给出：直到数据开始处（常见格式的文件头结束处、二进制数据），或直到某个自定义的文本。</td></tr>
<tr><td valign="top">Header value</td><td valign="top">File → Text, Number, Text, Boolean</td><td>文件头各行中某个名称的值（例如 Bias、Scan&gt;speed、:Z-CONTROLLER:）：同一行中名称之后的内容，或当名称单独一行时取下一行；作为文本和数值（若写有单位则带单位）。Found：存在该名称。</td></tr>
<tr><td valign="top">All metadata</td><td valign="top">Image or Curves or Grid or File → List, List, Values, Text, Number</td><td>文件头和文件信息中的所有条目（或仅名称中含有所输入的某个词的条目，a; b）：其名称和值作为文本列表，其中的数字作为数值（供 Table of values 使用），全部内容作为一个文本（名称 = 值，每项一行）。</td></tr>
<tr><td colspan="3"><b>图像处理 (Image processing)</b></td></tr>
<tr><td valign="top">Plane</td><td valign="top">Image → Image</td><td>减去对整幅图像拟合的平面（最小二乘）。</td></tr>
<tr><td valign="top">2nd-order fit</td><td valign="top">Image → Image</td><td>减去对整幅图像拟合的二阶曲面。</td></tr>
<tr><td valign="top">Polynomial fit</td><td valign="top">Image → Image</td><td>减去所选阶数的多项式曲面。</td></tr>
<tr><td valign="top">Flatten</td><td valign="top">Image → Image</td><td>从每条扫描线（或每列）中减去其偏移、直线或抛物线——或稳健偏移。</td></tr>
<tr><td valign="top">Derivative</td><td valign="top">Image → Image</td><td>图像沿 X 或 Y 的导数，在若干像素的区间上按所选模型计算。</td></tr>
<tr><td valign="top">Equalize</td><td valign="top">Image → Image</td><td>把颜色范围设为平均值 ± 若干个标准差（超出范围的值被截断）。</td></tr>
<tr><td valign="top">Smooth 3 × 3</td><td valign="top">Image → Image</td><td>每个像素替换为其周围 3 × 3 像素的平均值。</td></tr>
<tr><td valign="top">Gaussian smooth</td><td valign="top">Image → Image</td><td>每个像素取其周围像素的加权平均，权重在衰减距离（像素）处降至 1/e。</td></tr>
<tr><td valign="top">Matrix convolution</td><td valign="top">Image → Image</td><td>图像与某个预定义矩阵卷积。</td></tr>
<tr><td valign="top">Nonlinear filter</td><td valign="top">Image → Image</td><td>在方形像素窗口上取中值、保守去噪、最小值、最大值...。</td></tr>
<tr><td valign="top">Remove scars</td><td valign="top">Image → Image</td><td>沿扫描线的短亮条纹或暗条纹被其两侧的线替换。</td></tr>
<tr><td valign="top">Terrace levelling</td><td valign="top">Image → Image</td><td>台阶边缘之间找到的各台阶用对所有台阶拟合的同一背景调平。</td></tr>
<tr><td valign="top">Derivative (simple)</td><td valign="top">Image → Image</td><td>由相邻像素求沿 X 的导数（处理 ▸ 导数）。</td></tr>
<tr><td valign="top">Local plane / fit</td><td valign="top">Image → Image</td><td>对某一区域（以图像的 % 表示）拟合的平面（二阶或多项式曲面）从整幅图像中减去（处理 ▸ 平面 ▸ 局部平面…）。</td></tr>
<tr><td colspan="3"><b>校正 (Corrections)</b></td></tr>
<tr><td valign="top">Unrotate</td><td valign="top">Image → Image, Number</td><td>旋转图像，使其主方向（台阶边缘、原子排、晶格）沿坐标轴——自动寻找（处理 ▸ 畸变 ▸ 消除旋转）；Angle：旋转角度。</td></tr>
<tr><td valign="top">Line drift correction</td><td valign="top">Image → Image</td><td>去除沿扫描线逐线求得的漂移（每条线反向移回）。</td></tr>
<tr><td valign="top">Lawler–Fujita correction</td><td valign="top">Image → Image</td><td>去除原子晶格的缓变畸变（高级处理 ▸ Lawler–Fujita 校正），其 Bragg 峰自动寻找；或输出位移场。</td></tr>
<tr><td valign="top">Recalibrate image</td><td valign="top">Image → Image</td><td>重新校准图像的尺寸和数值：宽度、高度（带单位输入；为空：保持不变）、数值 × 系数 + 偏移、其单位。</td></tr>
<tr><td colspan="3"><b>掩模 (Masks)</b></td></tr>
<tr><td valign="top">Mask by level</td><td valign="top">Image → Image</td><td>高于、低于、介于或位于某些水平之外的像素的掩模（由 1 和 0 构成的图像）——水平以图像范围的 % 表示，或带单位输入。</td></tr>
<tr><td valign="top">Mask of scars</td><td valign="top">Image → Image</td><td>扫描线疤痕的掩模（与去除疤痕找到的相同）。</td></tr>
<tr><td valign="top">Combine masks</td><td valign="top">Image, Image → Image</td><td>A 且 B、A 或 B、A 非 B、仅其一、非 A。</td></tr>
<tr><td valign="top">Interpolate masked data</td><td valign="top">Image, Image → Image</td><td>被掩模的像素替换为由其周围插值得到的数值（处理 ▸ 掩模 ▸ 插值掩模数据）。</td></tr>
<tr><td valign="top">Plane outside the mask</td><td valign="top">Image, Image → Image</td><td>在掩模外（或内）拟合的平面（或二阶曲面）从整幅图像中减去。</td></tr>
<tr><td valign="top">Keep the masked part</td><td valign="top">Image, Image → Image</td><td>保留掩模内（或外）的像素，其余像素设为无数据（或某个值）。</td></tr>
<tr><td valign="top">Mask coverage</td><td valign="top">Image → Values</td><td>掩模覆盖图像的比例及其像素数。</td></tr>
<tr><td colspan="3"><b>几何 (Geometry)</b></td></tr>
<tr><td valign="top">Rotate</td><td valign="top">Image → Image</td><td>图像绕其中心旋转某个角度（逆时针）；90° 的倍数为精确旋转。</td></tr>
<tr><td valign="top">Mirror</td><td valign="top">Image → Image</td><td>图像水平（左 ↔ 右）或垂直镜像。</td></tr>
<tr><td valign="top">Redimension</td><td valign="top">Image → Image</td><td>把图像重新取样为所选的行数和列数。</td></tr>
<tr><td valign="top">Crop</td><td valign="top">Image → Image</td><td>保留图像的一部分：其左边缘和上边缘、宽度和高度，以图像的 % 表示。</td></tr>
<tr><td valign="top">Symmetrize</td><td valign="top">Image → Image</td><td>对图像在关于其中心的某一对称性的各操作（旋转、镜像）上求平均。</td></tr>
<tr><td colspan="3"><b>傅里叶 (Fourier)</b></td></tr>
<tr><td valign="top">2D FFT</td><td valign="top">Image → Image</td><td>图像的二维傅里叶变换（其模、功率、相位...），随 kx 和 ky 变化。</td></tr>
<tr><td colspan="3"><b>运算 (Arithmetic)</b></td></tr>
<tr><td valign="top">Combine two images</td><td valign="top">Image, Image → Image</td><td>系数 A · 图像 A (+、× 或 ÷) 系数 B · 图像 B，逐像素计算（像素相同的图像）：例如系数 B = −1 时为两幅图像之差。</td></tr>
<tr><td valign="top">Scale and offset</td><td valign="top">Image → Image</td><td>每个数值乘以一个系数并加上一个偏移（保持其单位，或使用输入的单位）。</td></tr>
<tr><td valign="top">Image formula</td><td valign="top">Image, Image, Number, Number → Image</td><td>由 A（以及 B、c、d；x、y：像素位置）逐像素计算出的新图像：例如 log10(abs(A))、A - 0.5*B、where(A &gt; c, A, c)、A * exp(-(x^2 + y^2) / d)。</td></tr>
<tr><td colspan="3"><b>分析 (Analysis)</b></td></tr>
<tr><td valign="top">Statistics</td><td valign="top">Image → Values</td><td>图像数值的平均值、中值、标准差、最小值、最大值和范围。</td></tr>
<tr><td valign="top">Roughness</td><td valign="top">Image → Values</td><td>图像的粗糙度参数：RMS (Sq)、平均 (Sa)、峰谷值、偏度、峰度、表面积比。</td></tr>
<tr><td valign="top">Grains (flooding)</td><td valign="top">Image → Values</td><td>图像在某一水平（以其高度范围的 % 表示）处的凹坑或凸起：其数目、平均面积、覆盖率和最近邻距离。</td></tr>
<tr><td valign="top">Maximum and minimum</td><td valign="top">Image → Values</td><td>最高值和最低值及其位置。</td></tr>
<tr><td valign="top">Autocorrelation</td><td valign="top">Image → Image</td><td>图像的自相关（随位移 Δx、Δy 变化）。</td></tr>
<tr><td valign="top">Cross-correlation</td><td valign="top">Image, Image → Image</td><td>两幅像素相同的图像的互相关。</td></tr>
<tr><td valign="top">Intensity histogram</td><td valign="top">Image, Image → Image, Values</td><td>两幅图像逐像素数值的二维直方图，以及其相关系数 r 和拟合直线。</td></tr>
<tr><td valign="top">Terraces &amp; step height</td><td valign="top">Image → Values, Image</td><td>台阶边缘之间找到的各台阶：台阶高度（及其误差）、台阶数目、调平后的图像。</td></tr>
<tr><td valign="top">Curvature</td><td valign="top">Image → Values</td><td>图像表面的主曲率和主曲率半径（拟合二次曲面）。</td></tr>
<tr><td valign="top">Profile</td><td valign="top">Image → Curves</td><td>从起点到终点（以图像的 % 表示）沿一条线的数值。</td></tr>
<tr><td valign="top">Average profile</td><td valign="top">Image → Curves</td><td>图像各列沿 X（或各行沿 Y）的平均，作为曲线（处理 ▸ 图像转曲线）。</td></tr>
<tr><td valign="top">Value at a point</td><td valign="top">Image → Number</td><td>图像在某一点（以图像的 % 表示）处的值。</td></tr>
<tr><td valign="top">Radial average</td><td valign="top">Image → Curves</td><td>图像在绕某个中心（以图像的 % 表示）的圆环上的平均值（及离散度），随半径变化。</td></tr>
<tr><td colspan="3"><b>曲线 (Curves)</b></td></tr>
<tr><td valign="top">Smooth curves</td><td valign="top">Curves → Curves</td><td>平滑每条曲线：滑动平均、高斯或 Savitzky–Golay。</td></tr>
<tr><td valign="top">Derivative of curves</td><td valign="top">Curves → Curves</td><td>每条曲线沿其 X 轴的导数。</td></tr>
<tr><td valign="top">Invert curves</td><td valign="top">Curves → Curves</td><td>反转每条曲线：y → −y，或关于 x = 0 镜像。</td></tr>
<tr><td valign="top">Level curves</td><td valign="top">Curves → Curves</td><td>从每条曲线中减去其（最小二乘）直线。</td></tr>
<tr><td valign="top">Redimension curves</td><td valign="top">Curves → Curves</td><td>把每条曲线重新取样为所选的点数。</td></tr>
<tr><td valign="top">Average curves</td><td valign="top">Curves → Curves</td><td>所有曲线的平均，作为一条曲线。</td></tr>
<tr><td valign="top">1D FFT of curves</td><td valign="top">Curves → Curves</td><td>每条曲线的傅里叶变换。</td></tr>
<tr><td valign="top">Curve statistics</td><td valign="top">Curves → Values</td><td>每条曲线的最大值、最小值（及其位置）、平均值和积分。</td></tr>
<tr><td valign="top">Integral of curves</td><td valign="top">Curves → Values</td><td>每条曲线在某个 X 范围上的积分（带单位输入：例如 −100 mV 到 100 mV）。</td></tr>
<tr><td valign="top">Curve formula</td><td valign="top">Curves, Number → Curves</td><td>由 x、y（以及 c）计算每条曲线的 Y：例如 y / max(y)、y - c*x、log10(abs(y))。</td></tr>
<tr><td valign="top">Recalibrate curves</td><td valign="top">Curves → Curves</td><td>X 和 Y × 系数 + 偏移，及其名称和单位。</td></tr>
<tr><td valign="top">Subtract a curve</td><td valign="top">Curves, Curves → Curves</td><td>从 A 的每条曲线中，在相同 X 处减去 B 的第一条曲线（× 一个系数）（处理 ▸ 曲线 ▸ 扣除）。</td></tr>
<tr><td valign="top">Merge curves</td><td valign="top">Curves, Curves → Curves</td><td>A 和 B 的曲线合在一起。</td></tr>
<tr><td valign="top">Pick a curve</td><td valign="top">Curves → Curves</td><td>从多条曲线中取一条（0 为第一条，−1 为最后一条）。</td></tr>
<tr><td valign="top">Align curves</td><td valign="top">Curves → Curves</td><td>把每条曲线沿 X 移动以对齐到参考曲线（处理 ▸ 曲线 ▸ 图表对齐）。</td></tr>
<tr><td valign="top">Curves to image</td><td valign="top">Curves → Image</td><td>把曲线一条叠一条地排成图像（处理 ▸ 曲线 ▸ 曲线转图像）。</td></tr>
<tr><td valign="top">Statistical quantities</td><td valign="top">Curves → Values</td><td>曲线的所有统计量（与 处理 ▸ 曲线 ▸ 统计 相同）。</td></tr>
<tr><td colspan="3"><b>拟合与峰 (Fitting &amp; peaks)</b></td></tr>
<tr><td valign="top">Find peaks</td><td valign="top">Curves → Values</td><td>第一条曲线中最突出的峰（或谷）：其位置、数值、高度、宽度、突出度。</td></tr>
<tr><td valign="top">Linear fit</td><td valign="top">Curves → Values, Curves</td><td>对第一条曲线拟合的直线：截距、斜率及其误差、R²；以及该直线。</td></tr>
<tr><td valign="top">Polynomial fit</td><td valign="top">Curves → Values, Curves</td><td>对第一条曲线拟合的多项式：其系数及其误差、R²；以及该曲线。</td></tr>
<tr><td valign="top">Baseline</td><td valign="top">Curves → Curves</td><td>从每条曲线中扣除（或除以）基线：多项式、通过端点、非对称最小二乘、Shirley、最小值。</td></tr>
<tr><td valign="top">Gap estimate</td><td valign="top">Curves → Values</td><td>由第一条曲线的形状估计的超导能隙：Δ、其中心、Γ…</td></tr>
<tr><td valign="top">Resonance estimate</td><td valign="top">Curves → Values</td><td>由第一条曲线估计的共振（近藤、Fano）：其中心、高度、半宽。</td></tr>
<tr><td valign="top">KPFM parabola</td><td valign="top">Curves → Values</td><td>对 Δf(V) 曲线拟合的抛物线：接触电势差 V_CPD（其顶点）。</td></tr>
<tr><td valign="top">Force deconvolution</td><td valign="top">Curves → Curves</td><td>用 Sader–Jarvis 或其他方法由 Δf(z) 曲线求得的针尖–样品作用力（及能量）。</td></tr>
<tr><td valign="top">Nonlinear curve fit</td><td valign="top">Curves → Values, Curves</td><td>对曲线拟合函数库中的某个函数（Gauss、Lorentz、Voigt、指数、Boltzmann、Lennard-Jones、Morse…）：其参数及其误差、R²，以及拟合曲线（高级处理 ▸ 拟合 ▸ 非线性曲线拟合）。</td></tr>
<tr><td valign="top">Force-distance fit</td><td valign="top">Curves → Values, Curves</td><td>对力曲线拟合针尖–样品作用力的模型（范德华、静电、Hertz、DMT、Sneddon、薄膜…）（高级处理 ▸ 拟合 ▸ 力-距离曲线拟合）。</td></tr>
<tr><td valign="top">Custom defined fit</td><td valign="top">Curves → Values, Curves</td><td>对曲线拟合输入的关于 x 和参数的公式（例如 y0 + A*exp(-x/t)、a*x^2 + b*x + c）（高级处理 ▸ 拟合 ▸ 自定义拟合）。</td></tr>
<tr><td valign="top">Superconducting gap fit</td><td valign="top">Curves → Values, Curves</td><td>对 dI/dV 谱拟合超导能隙——BCS、Dynes、各向异性、d 波、双能隙、McMillan、拆对…，包括温度和锁相展宽，以及正常或超导针尖（高级处理 ▸ 超导能隙 ▸ SC 能隙拟合）。</td></tr>
<tr><td valign="top">Kondo resonance fit</td><td valign="top">Curves → Values, Curves</td><td>对谱拟合近藤共振（Fano、Frota、Lorentz、劈裂），包括温度和锁相展宽（高级处理 ▸ Kondo 共振 ▸ Kondo 拟合）。</td></tr>
<tr><td colspan="3"><b>网格 (Grids)</b></td></tr>
<tr><td valign="top">Map at a sweep value</td><td valign="top">Grid → Image</td><td>网格在其扫描的某个值（带单位输入：例如 100 mV）处的图，取最接近的已记录值。</td></tr>
<tr><td valign="top">Integral map</td><td valign="top">Grid → Image</td><td>网格每条谱在扫描某一范围上的积分，作为图。</td></tr>
<tr><td valign="top">Average spectrum</td><td valign="top">Grid → Curves</td><td>网格所有谱的平均。</td></tr>
<tr><td valign="top">Spectrum at a point</td><td valign="top">Grid → Curves</td><td>网格在某一点（以其框架的 % 表示）处的谱。</td></tr>
<tr><td valign="top">Average spectrum of an area</td><td valign="top">Grid → Curves</td><td>某一区域（以框架的 % 表示）内各谱的平均。</td></tr>
<tr><td valign="top">Feature map</td><td valign="top">Grid → Image</td><td>在每条谱上测量所得内容的图（谱图 ▸ 网格的特征图与积分图）：某一能量处的值、某一范围内的平均值或积分、峰或谷的能量、高度、突出度、FWHM…</td></tr>
<tr><td valign="top">Ratio maps (Z, R)</td><td valign="top">Grid → Grid</td><td>消除设定值效应的比值图：Z(E) = g(+E)/g(−E)，或 R = I(+E)/|I(−E)|（E 从 From 到 To）。</td></tr>
<tr><td valign="top">Process every map</td><td valign="top">Grid → Grid</td><td>对网格的每幅图施加某个处理步骤（平面、平整、平滑…）。</td></tr>
<tr><td colspan="3"><b>高级 (Advanced)</b></td></tr>
<tr><td valign="top">Geometric phase analysis</td><td valign="top">Image → Image</td><td>晶格图像的几何相位分析（其两个 Bragg 峰自动寻找）：某个峰的相位或振幅，或应变图。</td></tr>
<tr><td valign="top">MFM force gradient</td><td valign="top">Image → Image</td><td>把 MFM 的相位、频移或振幅图像转换为针尖所受的力梯度。</td></tr>
<tr><td valign="top">Lift height shift</td><td valign="top">Image → Image</td><td>在更高（&gt; 0）或更低（&lt; 0）处测量时会得到的图像。</td></tr>
<tr><td valign="top">Cantilever tilt correction</td><td valign="top">Image → Image</td><td>去除偏离法线倾斜的针尖造成的不对称。</td></tr>
<tr><td valign="top">Magnetic and non-magnetic signals</td><td valign="top">Image, Image → Image, Image</td><td>两幅磁化方向相反的图像：磁性部分 (A − B)/2 和其余部分 (A + B)/2。</td></tr>
<tr><td colspan="3"><b>输出 (Outputs)</b></td></tr>
<tr><td valign="top">Save picture</td><td valign="top">Image, Text, Text → —</td><td>按某个调色板的颜色把图像保存为图片（可选择加上标尺）。</td></tr>
<tr><td valign="top">Save data</td><td valign="top">Image or Curves or Grid, Text, Text → —</td><td>以程序自己的格式保存数据（.yidata：可连同其设置和处理备注再次打开），或保存为 HDF5 / NeXus（.nxs：供其他程序使用——MATLAB、Python、Origin…）。</td></tr>
<tr><td valign="top">Save as text</td><td valign="top">Image or Curves or Grid, Text, Text → —</td><td>把数据保存为文本：图像为矩阵，曲线为列，网格为每行一条谱。</td></tr>
<tr><td valign="top">Table of values</td><td valign="top">Values, Values, Values → —</td><td>把在每个文件上测得的数值汇总到一张表中（每个文件一行），在所有文件处理完后写为 CSV 文件。</td></tr>
<tr><td valign="top">Show in a window</td><td valign="top">Image or Curves or Grid → —</td><td>在工作区的窗口中打开数据（最多所选的数量：运行很长时不会占满屏幕）。</td></tr>
<tr><td valign="top">Save 3D picture</td><td valign="top">Image, Text, Text → —</td><td>以某个调色板绘制图像的 3D 视图（处理 ▸ 3D 视图），保存为 PNG 图片。</td></tr>
<tr><td valign="top">Save 3D model (STL)</td><td valign="top">Image, Text, Text → —</td><td>把图像作为用于 3D 打印的实体（二进制 STL）。</td></tr>
<tr><td valign="top">Save animated GIF</td><td valign="top">List, Text, Text → —</td><td>把图像列表（例如网格的各幅图、每个文件的一幅图像）保存为 GIF 动画。</td></tr>
<tr><td valign="top">Save movie</td><td valign="top">List, Text, Text → —</td><td>把图像列表保存为程序的影片（.mpp：作为影片窗口打开）。</td></tr>
<tr><td valign="top">Write text file</td><td valign="top">Anything → —</td><td>在所有文件处理完后，把文本写入文本文件，每个文件一行（列表：每项一行）——例如文件名以及从其文件名和文件头读取的数值（Format text）。</td></tr>
<tr><td colspan="3"><b>探针 (Probes)</b></td></tr>
<tr><td valign="top">Probe</td><td valign="top">Anything → Anything</td><td>把其连线上流动的内容写入消息（对每个文件、每次迭代），并将其传递下去。</td></tr>
<tr><td valign="top">Message</td><td valign="top">Text → —</td><td>在消息中写一段文本（例如由 Format text 生成）。</td></tr>
<tr><td colspan="3"><b>注释 (Notes)</b></td></tr>
<tr><td valign="top">Note</td><td valign="top">— → —</td><td>写在流程图上的注释（不运行）。</td></tr>
</table>"""),
}
