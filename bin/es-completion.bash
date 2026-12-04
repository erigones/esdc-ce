# bash completion for es (Danube Cloud CLI)
_es_complete() {
    local cur prev
    COMPREPLY=()
    cur="${COMP_WORDS[COMP_CWORD]}"
    prev="${COMP_WORDS[COMP_CWORD-1]}"

    if [[ "$prev" == "--api-url" || "$prev" == "--token-store" || "$prev" == "--output" ]]; then
        return 0
    fi
    if [[ "$cur" == --* ]]; then
        COMPREPLY=( $(compgen -W "--api-url --api-key --timeout --verify --insecure --no-wait --retry --token-store --output --json --csv --tabulate --debug --help --completion" -- "$cur") )
        return 0
    fi
    if [[ $COMP_CWORD -eq 1 ]]; then
        COMPREPLY=( $(compgen -W "help get create set delete login logout resources" -- "$cur") )
        return 0
    fi
    COMPREPLY=( $(compgen -W "/vm/ /node/ /image/ /template/ /dc/ /network/ /task/ /system/" -- "$cur") )
}
complete -F _es_complete es
