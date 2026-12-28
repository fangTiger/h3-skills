"""用光流量水往哪边流：y 为负是离开镜头往画面上方走，x 为负是往左走

用法（需要 opencv）：python flow_check.py 片段.mp4,左,右,上,下,起始帧,结束帧 ...
左右上下是 0 到 1 的比例，框住水面，避开岸和堤；机位移动时要先扣掉镜头本身的位移。
"""
import sys

import cv2
import numpy as np

for a in sys.argv[1:]:
    f,x0,x1,y0,y1,n0,n1=a.split(','); c=cv2.VideoCapture(f); g=[];i=0
    while i<int(n1):
        ok,m=c.read()
        if not ok: break
        if i>=int(n0): g.append(cv2.cvtColor(m,cv2.COLOR_BGR2GRAY))
        i+=1
    h,w=g[0].shape; v=[]
    for k in range(0,len(g)-3,6):
        A,B=(z[int(float(y0)*h):int(float(y1)*h),int(float(x0)*w):int(float(x1)*w)] for z in (g[k],g[k+3]))
        p=cv2.goodFeaturesToTrack(A,200,.02,6)
        if p is None: continue
        q,st,_=cv2.calcOpticalFlowPyrLK(A,B,p,None,winSize=(25,25)); v.append(np.median((q-p).reshape(-1,2)[st.ravel()==1],0)/3)
    v=np.array(v); print(f,a.split(',')[5:],'中位漂移 x %.2f y %.2f 像素/帧，往上的时段 %d/%d'%(*np.median(v,0),(v[:,1]<0).sum(),len(v)))
