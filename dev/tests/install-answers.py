# Run install.sh on a pseudo terminal and answer its questions, in a test VM. Usage, in the repo's directory:
# python3 dev/tests/install-answers.py PATCH_NUMBER [STEP]
import os,pty,re,sys,time
patch,args=sys.argv[1],sys.argv[2:]
R=[(r'Replace it','y'),(r'Which one\? \[d\]','d'),(r'Install .* and its modules now\?','y')]
seen=''
def rd(fd):
    global seen
    b=os.read(fd,65536); seen+=b.decode('utf8','replace'); seen=seen[-6000:]
    if re.search(r'(\[[^\]\n]*\]|\(y/n\) \[.\]) $',seen):
        last=seen[seen.rfind('\n')+1:]; a=''
        if 'Which patch?' in seen[-700:] and 'Which one' in last: a=patch
        elif 'colours the console starts with' in seen[-250:] and 'Which one' in last: a='2'
        else:
            for p,v in R:
                if re.search(p,last): a=v; break
        seen=''; os.write(fd,(a+'\n').encode())
    return b
r=pty.spawn(['./install.sh']+args,rd)
print('\nEXIT',os.waitstatus_to_exitcode(r))
