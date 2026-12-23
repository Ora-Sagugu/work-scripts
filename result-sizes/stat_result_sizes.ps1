# 这是一个 PowerShell 脚本，文件名以 .ps1 结尾。
# PowerShell 是 Windows 自带的命令语言，用来查看文件、文件夹。
# 本脚本不修改任何数据，只打印每个子文件夹里 0\result 文本文件的大小。
#
# 在 Git Bash 里运行：
#   powershell -ExecutionPolicy Bypass -File ./stat_result_sizes.ps1
# 数据不在下面这个路径时，只改 $root 那一行。
# 资源管理器里类型为 Text Document、名字显示为 result 的文件，真实名字通常是 result.txt。

# $ 开头的是变量。$root 保存要统计的总文件夹路径。
# 引号里的文字是字符串，路径中的空格因此不会把路径拆开。
$root = "C:\Users\201107296\Desktop\New folder\trajectory_generation_results\NOK\whl1\PH04D\48\wh1_ph04d_regulation"

# Get-ChildItem：列出一个文件夹里的内容。可以把它理解成“打开文件夹看里面有什么”。
# -LiteralPath：按字面路径查找。路径里有空格时用它。
# -Directory：只要子文件夹，不要散落的文件。
# | 叫管道，把左边列出的每个文件夹交给右边继续处理。
# ForEach-Object：对每一个文件夹执行一次大括号 { } 里的代码。
# $_ 表示“当前这一个文件夹”。
Get-ChildItem -LiteralPath $root -Directory | ForEach-Object {
    # Join-Path：把两段路径拼成一个完整路径，相当于当前文件夹下面的 0 文件夹。
    # $_.FullName 是当前子文件夹的完整路径。
    $dir = Join-Path $_.FullName "0"

    # 再列出 0 文件夹里的文件。
    # -File：只要文件，不要子文件夹。
    # -ErrorAction SilentlyContinue：0 文件夹不存在时不弹出红色报错，继续看下一个。
    # Where-Object：按条件筛选。BaseName 是去掉扩展名后的名字，
    # 所以 result.txt 和 result 都会被选中。-eq 表示“等于”。
    # Select-Object -First 1：如果有多个同名文件，只取第一个。
    # 找到的文件放进变量 $f。没找到时 $f 是空的。
    $f = Get-ChildItem -LiteralPath $dir -File -ErrorAction SilentlyContinue |
        Where-Object { $_.BaseName -eq "result" } |
        Select-Object -First 1

    # if / else：如果找到了文件，走 if；否则走 else。
    if ($f) {
        # -f 是填空：{0} 放文件夹名，{1} 放 KB，{2} 放字节数。
        # 0.00 表示保留两位小数。1KB 等于 1024 字节。
        # $f.Length 是这个文本文件的字节数。
        "{0}  {1:0.00} KB  {2} bytes" -f $_.Name, ($f.Length / 1KB), $f.Length
    } else {
        # 当前子文件夹的 0 里面没有 result 文本文件。
        "{0}  MISSING" -f $_.Name
    }
}
