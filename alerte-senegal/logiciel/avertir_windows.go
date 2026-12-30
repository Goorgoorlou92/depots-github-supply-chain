package main

import (
	"syscall"
	"unsafe"
)

func avertir(texte string) {
	t, _ := syscall.UTF16PtrFromString(texte)
	n, _ := syscall.UTF16PtrFromString("Alerte Sénégal")
	syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(t)), uintptr(unsafe.Pointer(n)), 0x10)
}
