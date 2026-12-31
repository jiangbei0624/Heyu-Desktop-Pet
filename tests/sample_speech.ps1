$ErrorActionPreference="Stop"
$folder=Join-Path $PSScriptRoot '..\qa\speech318\phrases'
New-Item -ItemType Directory -Force -Path $folder |Out-Null
$phrases=@(
 "十分钟后提醒我喝水",
 "明天下午三点半提醒我去图书馆取书",
 "后天早上八点提醒我交作业",
 "鹤玉，帮我在半小时后提醒我拿快递",
 "提醒我，今天晚上九点四十五分，给妈妈打电话",
 "一个半小时后提醒我起来走一走",
 "下周一上午九点提醒我开周会",
 "二十秒后提醒我休息一下",
 "下午两点十五分，记得提醒我去开会",
 "十二月三十一号晚上八点提醒我给朋友发消息",
 "明天中午十二点提醒我吃饭",
 "今天下午六点去取快递",
 "三分钟以后叫我关火",
 "帮我设置一个提醒，明天上午十点半，去医院复查",
 "两小时三十分钟后提醒我出门",
 "周五下午四点一刻提醒我提交报告",
 "提醒我喝水",
 "取消",
 "我今天心情很好",
 "一分钟后提醒我起来活动活动",
 "十秒后提醒我喝水",
 "五分钟后提醒我站起来走一走",
 "明天早晨七点零五分提醒我出发",
 "后天下午四点一刻提醒我去图书馆",
 "下周五晚上八点提醒我看电影",
 "半个小时以后叫我拿外卖",
 "明天提醒我拿快递",
 "八点提醒我去开会",
 "今天和明天晚上八点提醒我读书",
 "每天下午三点半提醒我喝水",
 "今天晚上十点提醒我",
 "明天下午两点或者三点提醒我交作业",
 "过十五分钟通知我去取快递",
 "一个小时二十分钟后提醒我关电脑",
 "二十分钟以后提醒我开会",
 "三十秒以后提醒我看时间",
 "明天下午三点半提醒我去图书馆",
 "一分钟后提醒我交作业",
 "明天上午九点半提醒我去开会",
 "半分钟后提醒我休息一下"
)
$sp=New-Object -ComObject SAPI.SpVoice
$voices=$sp.GetVoices()
$voice=($voices|Where-Object {$_.GetDescription() -like '*Huihui*'}|Select-Object -First 1)
if(-not $voice){throw 'Microsoft Huihui offline voice not installed'}
$sp.Voice=$voice
$rate=0
foreach($txt in $phrases){
    $file=Join-Path $folder ('sample{0:d2}.wav' -f $rate)
    $out=New-Object -ComObject SAPI.SpFileStream
    $out.Format.Type=18
    $out.Open($file,3,$false)
    $sp.AudioOutputStream=$out
    $sp.Rate=($rate%3)
    try{$null=$sp.Speak($txt,0)}finally{$out.Close()}
    $rate++
}
Write-Output "$rate samples written locally."
