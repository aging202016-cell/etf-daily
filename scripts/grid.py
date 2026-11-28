import pandas as pd, numpy as np, matplotlib, matplotlib.pyplot as plt, mplfinance as mpf
from matplotlib import font_manager as fm
from matplotlib.lines import Line2D
fm.fontManager.addfont('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc')
F='Noto Sans CJK JP'; matplotlib.rcParams['font.family']=F
T=[('XLU','公用事業'),('XLP','必需消費'),('XLE','能源'),('XLB','原物料'),
   ('XLI','工業'),('XLV','醫療保健'),('BRK-B','波克夏 B'),('XLC','通訊服務'),
   ('SPY','大盤 S&P500'),('XLK','科技'),('XLY','非必需消費'),('XLF','金融')]
D={}
for t,_ in T:
    d=pd.read_csv(f'data/{t}.csv',parse_dates=['Date'],index_col='Date').sort_index()
    bad=d[(d.High<d[['Open','Close']].max(axis=1))|(d.Low>d[['Open','Close']].min(axis=1))]
    print(t,len(d),d.index[-1].date(),'bad:',len(bad)); D[t]=d
FULL={}
for t in D:
    h=pd.read_csv(f'data/hist/{t}.csv',parse_dates=['Date'],index_col='Date')
    h=h[h.index<D[t].index[0]]
    for c in ['Open','High','Low']: h[c]=h.Close
    h['Volume']=0
    FULL[t]=pd.concat([h[D[t].columns],D[t]]).sort_index()
SHOW=126
mc=mpf.make_marketcolors(up='#ff3b3b',down='#2ecc71',edge='inherit',wick='inherit',volume='inherit')
st=mpf.make_mpf_style(base_mpf_style='nightclouds',marketcolors=mc,gridstyle=':',rc={'font.family':F,'font.size':8})
fig=mpf.figure(style=st,figsize=(24,15))
gs=fig.add_gridspec(6,4,height_ratios=[3,1]*3,hspace=0.05,wspace=0.12,left=0.03,right=0.98,top=0.93,bottom=0.03)
for i,(t,lab) in enumerate(T):
    r,c=divmod(i,4); full=FULL[t]; d=full.iloc[-SHOW:]
    ax=fig.add_subplot(gs[2*r,c]); vx=fig.add_subplot(gs[2*r+1,c],sharex=ax)
    sma=[full.Close.rolling(n).mean().iloc[-SHOW:] for n in (20,55,200)]
    ap=[mpf.make_addplot(sma[k],ax=ax,color=cl,width=w) for k,(cl,w) in enumerate([('#f1c40f',1),('#c08a3e',1),('#ff3df5',1.8)]) if sma[k].notna().any()]
    mpf.plot(d,ax=ax,volume=vx,type='candle',addplot=ap,datetime_format='%m/%d',xrotation=0)
    l,p=d.iloc[-1],d.iloc[-2]; ch=(l.Close/p.Close-1)*100
    col='#ff5555' if ch>=0 else '#2ecc71'
    ax.text(0.01,0.97,f'{t}【{lab}】 {d.index[-1]:%m/%d} 收 {l.Close:.2f}  {ch:+.2f}%',transform=ax.transAxes,fontsize=12,color=col,fontweight='bold',va='top',bbox=dict(facecolor='black',alpha=.75,edgecolor='none'))
    ax.set_ylabel(''); vx.set_ylabel('')
    vx.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v,p:f'{v/1e6:.0f}M')); vx.yaxis.offsetText.set_visible(False)
    if r<2: vx.tick_params(labelbottom=False)
    plt.setp(ax.get_xticklabels(),visible=False)
fig.suptitle('美股類股 ETF 日線總覽（2026/06/01 – 11/27）  紅漲綠跌 ‧ 黃線 SMA20 ‧ 棕線 SMA55 ‧ 紫線 SMA200',fontsize=17,color='white',fontweight='bold')
fig.savefig('ETF_grid_1127.png',dpi=90,facecolor=fig.get_facecolor())

# comparison chart
plt.style.use('dark_background'); matplotlib.rcParams['font.family']=F
fig,(a1,a2)=plt.subplots(1,2,figsize=(18,8),gridspec_kw={'width_ratios':[2.2,1]})
cm=plt.get_cmap('tab20'); rows=[]; ends=[]
for i,(t,lab) in enumerate(T):
    s=D[t].Close; n=(s/s.iloc[0]-1)*100
    lw=2.8 if t=='SPY' else 1.4
    a1.plot(n.index,n.values,lw=lw,color='white' if t=='SPY' else cm(i),label=f'{lab} {t}')
    ends.append([n.iloc[-1],n.index[-1],f'{lab} {n.iloc[-1]:+.1f}%','white' if t=='SPY' else cm(i)])
    wk=(s.iloc[-1]/s[s.index<='2026-11-20'].iloc[-1]-1)*100
    rows.append((t,lab,n.iloc[-1],wk))
ends.sort(key=lambda e:e[0]); ys=[e[0] for e in ends]
for k in range(1,len(ys)): ys[k]=max(ys[k],ys[k-1]+1.6)
X=max(e[1] for e in ends)+pd.Timedelta(days=2)
for e,yy in zip(ends,ys): a1.text(X,yy,e[2],color=e[3],fontsize=9,va='center')
a1.axhline(0,color='gray',lw=.8); a1.set_title('自 6/1 起累計漲跌幅 (%)',fontsize=14,loc='left'); a1.grid(alpha=.2)
a1.xaxis.set_major_formatter(matplotlib.dates.DateFormatter('%m/%d')); a1.set_xlim(right=a1.get_xlim()[1]+18)
r=sorted(rows,key=lambda x:x[2]); y=np.arange(len(r))
a2.barh(y,[x[2] for x in r],color=['#ff3b3b' if x[2]>=0 else '#2ecc71' for x in r])
a2.set_yticks(y,[f'{x[1]} {x[0]}' for x in r],fontsize=10)
for yy,x in zip(y,r): a2.text(x[2],yy,f' {x[2]:+.1f}% ',va='center',ha='left' if x[2]>=0 else 'right',fontsize=9)
a2.axvline(0,color='gray',lw=.8); a2.set_title('6/1 → 11/27 漲跌幅排名',fontsize=14,loc='left'); a2.grid(axis='x',alpha=.2)
a2.set_xlim(min(x[2] for x in r)-8,max(x[2] for x in r)+8)
fig.suptitle('美股類股 ETF 強弱比較（截至 2026/11/27 收盤）',fontsize=16,fontweight='bold')
fig.tight_layout(); fig.savefig('ETF_compare_1127.png',dpi=100)
for x in sorted(rows,key=lambda x:-x[2]): print(f'{x[0]:6}{x[1]:8} since6/1 {x[2]:+6.1f}%  wk {x[3]:+5.1f}%')
