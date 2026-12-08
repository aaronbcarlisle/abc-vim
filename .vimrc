" -- Start Up Settings ---

" turn off filetype and compatible for Vundle setup
set nocompatible
filetype off

" locate the abc-vim files. install.sh puts them in ~/.vim, install.ps1 in
" %USERPROFILE%\vimfiles. On Windows, gvim (win32) and Git Bash's vim (unix)
" both read this same ~/.vimrc but default to different dirs, so use whichever
" checkout actually exists -- marked by the vendored colors/hybrid.vim --
" preferring the platform default. Guarded on !has('ide'): IdeaVim sources
" this file but has none of these dirs.
if !has ("ide")
    let s:candidates = has("win32")
          \ ? ['$USERPROFILE/vimfiles', '$USERPROFILE/.vim']
          \ : ['~/.vim', '~/vimfiles']
    let s:vim_dir = expand(s:candidates[0])
    for s:dir in s:candidates
        if filereadable(expand(s:dir . '/colors/hybrid.vim'))
            let s:vim_dir = expand(s:dir)
            break
        endif
    endfor
    let s:vim_dir = substitute(s:vim_dir, '\\', '/', 'g')

    " add a dir to 'runtimepath' unless it is already there, so re-sourcing
    " $MYVIMRC on save does not stack duplicates.
    function! s:AddRtp(dir, prepend) abort
        for l:p in split(&runtimepath, ',')
            if substitute(expand(l:p), '\\', '/', 'g') ==? a:dir
                return
            endif
        endfor
        let &runtimepath = a:prepend ? a:dir . ',' . &runtimepath
              \ : &runtimepath . ',' . a:dir
    endfunction

    " vim only adds ~/.vim or ~/vimfiles (whichever is its default) by itself;
    " without this 'colorscheme hybrid' below fails silently when the setup
    " lives in the other one.
    call s:AddRtp(s:vim_dir, 1)

    " re-map swap, backup and undo directories
    let &directory = s:vim_dir . '/swap//'
    let &backupdir = s:vim_dir . '/backup//'
    let &undodir = s:vim_dir . '/undo//'
endif

" system prep for unix/windows platforms
if has ("win32")
    set clipboard=unnamed
    set shell=cmd

    " set some default gvim settings
    if has("gui_running")
        set guifont=Lucida_Console:h10
        set showtabline=0
        set guioptions-=m "remove menu bar
        set guioptions-=T "remove toolbar
    endif

elseif has ("unix")
    " this ensures the clipboard buffer works with linux terminal.
    " 'unnamedplus' is an X11-only feature in classic Vim: on a build without
    " +xterm_clipboard (the MSYS2/Git-Bash vim is one) setting it silently
    " does nothing, so yanks never reach the system clipboard while puts still
    " read it -- which looks like "p pastes whatever I copied before vim".
    " Fall back to 'unnamed' (the '*' register), which on Windows is the real
    " system clipboard.
    if has('unnamedplus')
        set clipboard=unnamedplus
    else
        set clipboard=unnamed
    endif
    set shell=/bin/sh
endif

" git cannot track empty directories, so a fresh clone has no swap/backup/undo
" dirs and 'undofile' writes would error. Create them here rather than relying
" on the installer, so a plain clone works too.
" guarded on !has('ide'): IdeaVim sources this file via .ideavimrc but has no
" 'directory'/'backupdir'/'undodir' and no mkdir(), so the loop would throw on
" every IDE start. silent! keeps a failed mkdir (path exists as a file, parent
" not writable) from aborting the rest of $MYVIMRC and silently dropping the
" mappings and colorscheme below.
if !has ("ide")
    for s:dir in [&directory, &backupdir, &undodir]
        let s:path = expand(substitute(s:dir, '/\+$', '', ''))
        if !isdirectory(s:path) && !filereadable(s:path)
            silent! call mkdir(s:path, 'p')
        endif
    endfor
endif


" IdeaVim sources this file via .ideavimrc but cannot run Vundle. IdeaVim
" exposes has('ide'); there is no has('pycharm') -- that always returned 0, so
" this guard never actually fired.
if !has ("ide")
    " -- Vundle Setup --

    " Vundle lives in bundle/ under the abc-vim dir found above. If it is not
    " installed yet (a plain clone before running an installer), skip the
    " plugins instead of failing with E117 on vundle#begin at every start.
    let s:bundle_dir = s:vim_dir . '/bundle'
    if isdirectory(s:bundle_dir . '/Vundle.vim')
        call s:AddRtp(s:bundle_dir . '/Vundle.vim', 0)
        call vundle#begin(s:bundle_dir)

        " some useful plugins
        Plugin 'jlanzarotta/bufexplorer'
        Plugin 'jiangmiao/auto-pairs'
        Plugin 'dense-analysis/ale'
        Plugin 'octol/vim-cpp-enhanced-highlight'
        Plugin 'preservim/nerdcommenter'
        Plugin 'tpope/vim-fugitive'
        Plugin 'aaronbcarlisle/python-syntax-enhanced'

        call vundle#end()
    endif
endif

" -- Basic Settings ---

" set encoding
set encoding=utf-8
set fileencoding=utf-8

" turn on filetype detection and syntax highlighting
syntax on
filetype on

" enable loading indent file for filetype
filetype plugin indent on

" set the mapleader to be comma ',' for faster keybinds
let mapleader=','

" mark the column after 'textwidth' and 120 for C++ and SDK APIs
set colorcolumn=+1,120
highlight ColorColumn ctermbg=DarkGray

" turn on line numbers (with relative line numbers for easier movement)
set number
set norelativenumber

" autosource vim on save
augroup reload_vimrc
   autocmd!
   autocmd BufWritePost $MYVIMRC source $MYVIMRC
augroup END

" cursorline settings
set cursorline
highlight Cursorline cterm=None

" enable mouse mode
set mouse=a

" Cursor shape configuration for different modes (console/terminal)
" This makes the cursor change shape based on the mode you're in
if !has("gui_running")
    " Insert mode - vertical bar (thin line cursor)
    let &t_SI = "\e[6 q"
    " Replace mode - underline cursor
    let &t_SR = "\e[4 q"
    " Normal mode - block cursor (full block)
    let &t_EI = "\e[2 q"

    " Reset cursor when exiting vim
    augroup RestoreCursor
        autocmd!
        autocmd VimLeave * let &t_me="\e[0 q"
    augroup END
endif

" make command line one line high
set ch=1

" keep 3 lines when scrolling
set scrolloff=3

" always set autoindenting on
set autoindent

" turn off error bells. 'noerrorbells' only silences bells for error *messages*,
" so Esc-in-normal-mode and a failed put still rang the bell -- which in a
" terminal surfaces as a full-screen reverse-video flash (t_vb is "\e[?5h",
" DECSCNM). 'belloff=all' stops the bell being generated at all, and clearing
" t_vb removes the flash sequence itself as a backstop.
set noerrorbells
set belloff=all
set novisualbell
set t_vb=

" show title in console title bar
set title

" don't jump to first character when paging
set nostartofline

" set backspace character value
set backspace=2

" show matching <> (html mainly) as well
set matchpairs+=<:>

" jump to matching brace immediately after insert
set showmatch

" time vim will sit on the matching brace
set matchtime=3

" abbreviate messages
set shortmess=atI

" highlight search items
set hlsearch

" completion setup (add dictionary completion)
set complete+=k
" point 'k' completion at a system word list when available; on Windows there
" is no standard location so it silently falls back to runtimepath word files.
if !has("win32") && filereadable('/usr/share/dict/words')
    set dictionary+=/usr/share/dict/words
endif

" tab completion
set wildmenu
set wildmode=longest,list,full

" ignore setup
set wildignorecase
set wildignore+=*.pyc,*.autosave,*~,*.exr,*.png,*.gif,*.bcd,*.jpg,*.jpeg,*.mp4,*.pc2,*.aus,*.hip,*.abc,*.xcf,*.pdf,*.tgz,*.tar,*.gz

" increase history
set history=10000

" increase number of undos
set undolevels=10000

" set cursor to go everywhere
set virtualedit=all

" search while typing
set incsearch

" smart case-insensitive search (case-insensitive unless capital letter used)
set ignorecase
set smartcase

" Use the / instead of \ (Windows only; has no effect on Unix and errors in
" some builds when set unconditionally)
if has("win32")
    set shellslash
endif

" no word wrap
set nowrap

" remember vim history on startup
set viminfo='1000,h

" always show status line with useful information
set laststatus=2
set statusline=%F%m%r%h%w\ [%{&ff}]\ [%Y]\ [%p%%]\ [Line:\ %l/%L,\ Col:\ %c]

" this removes the characters between split windows (use vert for vertical splits)
set fillchars=vert:\ ,fold:-

" this allows vim to work with buffers so no warnings when switching modified buffers
set hidden

" Persistent undos
set undofile

" set information to save when creating a session
set sessionoptions=buffers,resize,winpos,winsize

" reload files changed outside Vim (Claude edits) when Vim regains focus or a
" buffer is entered
set autoread

" set the language to everything NOT American English.
set spelllang=en_gb,en_au,en_ca

" ensure that all auto-formatting is minimal
set formatoptions=

" these are set up at the recommendation of Steve Losh's 'Learn Vimscript the Hardway'
if has("autocmd")

   " automatically delete trailing white spaces on save (BufWritePre only, so
   " merely opening or switching buffers never edits them or jumps the cursor)
   augroup clear_whitespace
       autocmd!
       autocmd BufWritePre * let b:ws_view = winsaveview() |
           \ silent! keeppatterns %s/[\r \t]\+$// |
           \ call winrestview(b:ws_view)
   augroup END

   " (syntax is already enabled globally via 'syntax on' near the top; a
   " BufEnter autocmd that re-ran it would undo the ,sy / :syntax off toggle.)

   augroup reload_changed
       autocmd!
       autocmd FocusGained,BufEnter * silent! checktime
   augroup END

   " set current directory to that of the opened files
   augroup set_working_path
       autocmd!
       autocmd BufEnter,BufWrite * silent! lcd %:p:h
   augroup END

   " set some filtype stuff up
   augroup set_filetypes
       autocmd!
       autocmd BufRead,BufNewFile *.ma setf mel
       autocmd BufRead,BufNewFile SConstruct setf python
       autocmd BufRead,BufNewFile wscript setf python
       autocmd BufNewFile,BufRead *.zsh,.zshrc,.zshenv,.zprofile,.zlogin,.zlogout setlocal filetype=zsh
   augroup END

   " filetype specific tabbing, the fallback for repos without an
   " .editorconfig (the editorconfig package below runs after it)
   augroup set_tabbing
       autocmd!
       autocmd FileType * setlocal ts=4 sts=4 sw=4 noexpandtab cindent
       autocmd FileType python,vim,vimrc,yaml setlocal ts=4 sts=4 sw=4 expandtab
   augroup END

   " default textwidth: 80, and ruff's default of 88 for Python
   set textwidth=80
   augroup set_text_width
       autocmd!
       autocmd FileType python setlocal textwidth=88
   augroup END
endif

" echo current file path and put in middle mouse buffer
noremap <Leader>f :let @*=expand('%:p')<CR>:echom @*<CR>

" folding settings
set foldmethod=indent "fold based on indent
set foldnestmax=10 "deepest fold is 10 levels
set nofoldenable "dont fold by default
set foldlevel=1 "this is just what i use

" -- Key Bindings ---

" show the syntax group under the cursor (for checking highlighting)
nnoremap <F10> :echo synIDattr(synID(line('.'), col('.'), 1), 'name')<CR>

" write/quit keybinds
nnoremap <Leader>w :w!<CR>
nnoremap <Leader>q :q<CR>
nnoremap <Leader>bd :bd<CR>

" pane split keybinds
nnoremap <Leader>v :vsplit<CR>
nnoremap <Leader>h :sp<CR>

" clear highlights with spacebar
noremap <silent> <Space> :nohlsearch <CR>

" add keybind for horizontal scroll
noremap <silent> <leader>o 30zl
noremap <silent> <leader>i 30zh

" add keybind for syntax highlighting toggle
noremap <leader>sy :if exists("g:syntax_on") <Bar> syntax off <Bar> else <Bar> syntax on <Bar> endif <CR>

" toggle relative line numbers
nnoremap <leader>rn :set relativenumber!<CR>

" make j and k to be more vim like
nnoremap j gj
nnoremap k gk
vnoremap j gj
vnoremap k gk

" setup navigation to be more Vim like
nnoremap <C-J> <C-W>j
nnoremap <C-K> <C-W>k
nnoremap <C-H> <C-W>h
nnoremap <C-L> <C-W>l

" fast edit the .vimrc file using ,x
nnoremap <Leader>x :e ~/.vimrc<CR>

" setup Python execution hotkey
if has ("win32")
    nnoremap <Leader>e :!python %<CR>
elseif has ("unix")
    nnoremap <Leader>e :!/usr/bin/env python %<CR>
endif

" reselect visual block after indent/outdent
vnoremap < <gv
vnoremap > >gv

if !has ("ide")

    " fast install Plugins
    nnoremap <Leader>p :PluginInstall<CR>

    " modify and set the hybrid colorscheme
    set t_Co=256
    set background=dark
    silent! colorscheme hybrid

    " set keybind for bufexplorer toggle
    nnoremap <Leader>bb :ToggleBufExplorer<CR>

    " -- Plugin Settings --

    " Additional python syntax highlighting (read by python-syntax-enhanced
    " and by Vim's own python syntax)
    let python_highlight_all=1

    " PEP 8 hanging indents for Vim's python indent: one level after an open
    " bracket, and the closing bracket back at the start of the opening line:
    "   foo = [
    "       1, 2, 3,
    "   ]
    " extend() rather than a fresh {} so re-sourcing $MYVIMRC keeps the
    " defaults the indent script already filled in.
    let g:python_indent = extend(get(g:, 'python_indent', {}), {
          \ 'open_paren': 'shiftwidth()',
          \ 'nested_paren': 'shiftwidth()',
          \ 'continue': 'shiftwidth()',
          \ 'closed_paren_align_last_line': v:false,
          \ }, 'force')

    " set bufexplorer keybinds
    let g:bufExplorerSplitHorzSize=1

    " follow each repo's .editorconfig (indent, line length); ships with Vim 9.1
    " colorcolumn already marks 'textwidth', so the package needn't add one
    let g:EditorConfig_max_line_indicator = 'none'
    silent! packadd! editorconfig

    " ALE: lint with the same tools Claude's lint hook uses, and only those
    let g:ale_linters_explicit = 1
    let g:ale_linters = {
          \ 'python': ['ruff'],
          \ 'cpp': ['clangd'],
          \ }

    " set octol settings for C++
    let g:cpp_class_scope_highlight=1
    let g:cpp_experimental_template_highlight=1
endif
