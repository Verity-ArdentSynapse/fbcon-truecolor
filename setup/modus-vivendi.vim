" SPDX-License-Identifier: GPL-3.0-or-later
" Modus Vivendi for Vim: black background, colours of the Modus themes (Protesilaos Stavrou).
" The cterm numbers are the 16 terminal colours, for consoles without 24-bit colour.
highlight clear
if exists('syntax_on') | syntax reset | endif
set background=dark
let g:colors_name = 'modus-vivendi'

function! s:hi(group, fg, cfg, bg, cbg, ...) abort
	let l:attr = a:0 ? a:1 : 'NONE'
	execute 'highlight' a:group 'guifg='.a:fg 'ctermfg='.a:cfg 'guibg='.a:bg 'ctermbg='.a:cbg 'gui='.l:attr 'cterm='.l:attr
endfunction
let s:n = 'NONE'

" Interface
call s:hi('Normal',       '#ffffff', 'NONE', '#000000', 'NONE')
call s:hi('LineNr',       '#989898', 8,  s:n, s:n)
call s:hi('CursorLineNr', '#ffffff', 15, s:n, s:n, 'bold')
call s:hi('CursorLine',   s:n, s:n, '#2f3849', s:n)
call s:hi('CursorColumn', s:n, s:n, '#2f3849', s:n)
call s:hi('ColorColumn',  s:n, s:n, '#303030', s:n)
call s:hi('Visual',       s:n, s:n, '#5a5a5a', 8)
call s:hi('Search',       '#000000', 0, '#d0bc00', 3)
call s:hi('IncSearch',    '#000000', 0, '#feacd0', 5)
call s:hi('MatchParen',   '#ffffff', 15, '#2f7f9f', 4, 'bold')
call s:hi('StatusLine',   '#ffffff', 15, '#505050', 8, 'bold')
call s:hi('StatusLineNC', '#969696', 7, '#2d2d2d', 0)
call s:hi('TabLine',      '#c6daff', 7, '#303030', 0)
call s:hi('TabLineFill',  '#989898', 7, '#1e1e1e', 0)
call s:hi('TabLineSel',   '#ffffff', 15, '#000000', 0, 'bold')
call s:hi('VertSplit',    '#646464', 8, s:n, s:n)
call s:hi('Pmenu',        '#ffffff', 7, '#303030', 0)
call s:hi('PmenuSel',     '#ffffff', 15, '#535353', 8, 'bold')
call s:hi('PmenuSbar',    s:n, s:n, '#1e1e1e', 0)
call s:hi('PmenuThumb',   s:n, s:n, '#646464', 7)
call s:hi('Folded',       '#c6daff', 7, '#1e1e1e', 0)
call s:hi('FoldColumn',   '#989898', 7, s:n, s:n)
call s:hi('SignColumn',   s:n, s:n, s:n, s:n)
call s:hi('NonText',      '#646464', 8, s:n, s:n)
call s:hi('SpecialKey',   '#646464', 8, s:n, s:n)
call s:hi('Directory',    '#2fafff', 4, s:n, s:n)
call s:hi('Title',        '#ffffff', 15, s:n, s:n, 'bold')
call s:hi('ErrorMsg',     '#ff5f59', 1, s:n, s:n, 'bold')
call s:hi('WarningMsg',   '#fec43f', 3, s:n, s:n, 'bold')
call s:hi('MoreMsg',      '#44bc44', 2, s:n, s:n)
call s:hi('ModeMsg',      '#ffffff', 15, s:n, s:n, 'bold')
call s:hi('Question',     '#44bc44', 2, s:n, s:n)
call s:hi('WildMenu',     '#000000', 0, '#2fafff', 4)

" Code
call s:hi('Comment',      '#989898', 7, s:n, s:n)
call s:hi('Constant',     '#00bcff', 4, s:n, s:n)
call s:hi('String',       '#79a8ff', 12, s:n, s:n)
call s:hi('Identifier',   '#00d3d0', 6, s:n, s:n)
call s:hi('Function',     '#feacd0', 5, s:n, s:n)
call s:hi('Statement',    '#b6a0ff', 13, s:n, s:n)
call s:hi('PreProc',      '#ff7f9f', 9, s:n, s:n)
call s:hi('Type',         '#6ae4b9', 14, s:n, s:n)
call s:hi('Special',      '#f78fe7', 5, s:n, s:n)
call s:hi('Underlined',   '#79a8ff', 12, s:n, s:n, 'underline')
call s:hi('Error',        '#ff5f59', 1, s:n, s:n, 'bold')
call s:hi('Todo',         '#fec43f', 3, s:n, s:n, 'bold')

" Differences and spelling
call s:hi('DiffAdd',      '#a0e0a0', 2, '#00381f', 0)
call s:hi('DiffChange',   '#efef80', 3, '#363300', 0)
call s:hi('DiffDelete',   '#ffbfbf', 1, '#4f1119', 0)
call s:hi('DiffText',     '#efef80', 0, '#4a4a00', 3, 'bold')
highlight SpellBad   guifg=NONE guibg=NONE guisp=#ff5f59 gui=undercurl ctermfg=1 ctermbg=NONE cterm=underline
highlight SpellCap   guifg=NONE guibg=NONE guisp=#fec43f gui=undercurl ctermfg=3 ctermbg=NONE cterm=underline
