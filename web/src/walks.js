// 编辑示例，与用户帖子、实时推荐分开。每站预留一小时，含前往下一站的时间。
export const walks = [
  {
    id: 'beihai', city: '北京', title: '北海边，慢慢走', mood: '放松身心',
    intent: '想在湖边散散心，少爬坡，留点独处的时间',
    keywords: '放空 清静 散步 一个人 独处 湖畔 公园 休息',
    start: 9,
    stops: [
      ['北海公园南门', '从南门沿湖向北走，找个能望见白塔的位置。今天不用登塔。'],
      ['濠濮间', '拐进小园，沿着曲桥看看水里的倒影。走累了，就在廊下坐一会儿。'],
      ['静心斋', '沿东岸走到北岸，在园里听一会儿水声，最后从北门离开。'],
    ],
  },
  {
    id: 'teahouse', city: '成都', title: '和家人喝碗盖碗茶', mood: '陪伴家人',
    intent: '想陪爸妈喝茶聊天，走慢一点，中间多坐坐',
    keywords: '爸妈 父母 茶馆 家庭 休闲 盖碗茶 慢生活',
    start: 13,
    stops: [
      ['人民公园', '从公园正门慢慢走到湖边，沿路看看当地人的午后生活。'],
      ['鹤鸣茶社', '找一桌坐下，各点一碗茶。把下一站先放一边，听家人讲讲旧事。'],
      ['宽窄巷子', '还有精神就往北走，在巷口挑一家小吃店。人多时也可以留在公园续茶。'],
    ],
  },
  {
    id: 'hutong', city: '北京', title: '追着晚霞逛胡同', mood: '街头摄影',
    intent: '想拍老城的街景和傍晚的光，不赶景点',
    keywords: '拍照 出片 相机 夕阳 日落 胡同 城市漫步 摄影',
    start: 15,
    stops: [
      ['钟鼓楼广场', '从广场边缘找角度，把红墙、屋檐和过往的自行车放进同一个画面。'],
      ['烟袋斜街', '沿鼓楼外大街往南，转进斜街。试着用门框和招牌给光影取景。'],
      ['银锭桥', '到桥边看看后海的天色。日落时间随季节变化，出发前可以把整条路线前后平移。'],
    ],
  },
];

export function matchesWalk(walk, query) {
  const haystack = [walk.city, walk.title, walk.mood, walk.intent, walk.keywords,
    ...walk.stops.flat()].join(' ');
  return query.trim().split(/\s+/).every(word => haystack.includes(word));
}

export function planWalk(walk, hours) {
  const clock = h => String(h).padStart(2, '0') + ':00';
  // 短线保留核心的前两站，避免为了塞进所有景点压缩休息时间。
  const stops = walk.stops.slice(0, hours).map(([name, note], i) =>
    ({ name, note, at: clock(walk.start + i) }));
  const range = clock(walk.start) + '–' + clock(walk.start + stops.length);
  const names = stops.map(stop => stop.name).join(' → ');
  return {
    stops, range,
    prompt: `我在${walk.city}，${walk.intent}。计划 ${range}（${stops.length} 小时）走这条路线：${names}。请帮我看看怎么安排更合适。`,
    text: [`${walk.city} · ${walk.title}  ${range}`,
      ...stops.map(s => `${s.at} ${s.name}｜${s.note}`),
      '示例时间含转场，开放与预约信息请在出发前确认。'].join('\n'),
  };
}
