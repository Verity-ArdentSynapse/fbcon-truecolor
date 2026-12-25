#!/bin/sh
# Show what the console can do. Works in any terminal.
e=$(printf '\033')
printf '24-bit background, then foreground:\n'
awk -v e="$e" 'BEGIN{n=60; for(k=0;k<2;k++){for(i=0;i<n;i++){h=i/n*6; x=h%2-1; if(x<0)x=-x; x=1-x; r=g=b=0;
 if(h<1){r=1;g=x}else if(h<2){r=x;g=1}else if(h<3){g=1;b=x}else if(h<4){g=x;b=1}else if(h<5){r=x;b=1}else{r=1;b=x}
 printf "%s[%d;2;%d;%d;%dm%s",e,k?38:48,r*255,g*255,b*255,k?"#":" "} printf "%s[0m\n",e}
 for(i=0;i<n;i++)printf "%s[48;2;%d;%d;%dm ",e,i*4,i*4,i*4; printf "%s[0m\n",e
 print "256 colours:"; for(r=0;r<6;r++){for(c=0;c<36;c++)printf "%s[48;5;%dm ",e,16+r*36+c; printf "%s[0m\n",e}
 for(i=232;i<256;i++)printf "%s[48;5;%dm  ",e,i; printf "%s[0m\n",e
 print "16 colours, normal and bright background:"; for(i=0;i<8;i++)printf "%s[%dm   ",e,40+i; printf "%s[0m\n",e; for(i=0;i<8;i++)printf "%s[%dm   ",e,100+i; printf "%s[0m\n",e}'
printf '%s[48;2;30;30;46m%s[38;2;205;214;244mCatppuccin %s[38;2;203;166;247mmauve %s[38;2;166;227;161mgreen %s[38;2;250;179;135mpeach %s[7mreverse%s[0m\n' "$e" "$e" "$e" "$e" "$e" "$e" "$e"
