10 PRINT "  *** DISK BASIC ***     FAT12 RANDOM FILE DEMO"
20 OPEN "R",1,"DEMO.DAT",16
30 FIELD #1,2 AS C$,14 AS T$
40 GET #1,1
50 N=CVI(C$)+1
60 LSET C$=MKI$(N)
70 LSET T$="DISK BASIC"
80 PUT #1,1
90 CLOSE
100 OPEN "R",1,"DEMO.DAT",16
110 FIELD #1,2 AS C$,14 AS T$
120 GET #1,1
130 PRINT "  Reopened A:DEMO.DAT and read record";LOC(1)
140 PRINT "  Visit number";CVI(C$)
150 CLOSE
160 PRINT "  Run the demo again to see the count increase."
