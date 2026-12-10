# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Simplified Chinese (简体中文): the pages of :mod:`yispm.gui.manual.ch_advanced`.
Each page: (the fingerprint of the English page, title, summary, body) — see
:mod:`yispm.gui.manual.translation`."""

PAGES = {
    'advanced': (
        '79693802d8',
        '高级处理',
        '拟合、峰与基线、超导能隙、近藤共振、栅压依赖的 STS 与成像、QPI、漂移校正、几何相位分析、谱学图、ncAFM 和调色板。',
        """
<p><m>高级处理</m>菜单中的工具。大多数工具会在数据旁打开<b>自己的窗口</b>——数据窗口
不会改变——其结果通过<i>创建窗口</i>在新窗口中打开。这些窗口中的每幅图（GPA、
Lawler–Fujita、拟合的残差和样本曲线、峰分析器的预览、谱学图、频移
解卷积、KPFM）的左下角都有各自的<i>创建窗口</i>，仅在鼠标悬停其上时显示：将该图
所显示的内容放入单独的窗口。拟合窗口会在其所属曲线窗口的图上绘出拟合范围（蓝色带）和
拟合结果；每个曲线窗口同一时间只能有一个此类工具。</p>
<p>各拟合窗口采用统一的设计：在图上选定拟合范围、由数据求得的初始值、固定的
参数和边界、迭代、带误差的参数、统计量、残差、<i>复制报告</i>和<i>创建
窗口</i>。[[advanced.fit-results]] 说明如何解读其结果。</p>
"""),
}
