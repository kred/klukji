#!/usr/bin/env python3
"""Strip comments and redundant whitespace from a Klukji source file."""
import re, sys
src=open(sys.argv[1]).read()
# remove ; comments (bcomp sources contain no string literals)
src=re.sub(r';[^\n]*','',src)
# collapse whitespace
src=re.sub(r'\s+',' ',src)
# no space next to parentheses
src=re.sub(r'\(\s+','(',src)
src=re.sub(r'\s+\)',')',src)
src=src.strip()+'\n'
open(sys.argv[2],'w').write(src)
print(len(src))
