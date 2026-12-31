# /etc/profile.d/fbcon-truecolor.sh
# Tell programs about the colours of the Linux console, but only if the running
# kernel has the fbcon-truecolor patch: other kernels turn them into 16 colours.
if [ -z "${SSH_CONNECTION}" ]; then
	case ${TERM} in linux|linux-16color)
		if [ "$(cat /sys/class/graphics/fbcon/truecolor 2>/dev/null)" = 1 ]; then
			export COLORTERM=truecolor
			if [ -e /etc/terminfo/l/linux-256color ] || [ -e /usr/share/terminfo/l/linux-256color ]; then
				export TERM=linux-256color
			fi
		fi
	esac
fi
