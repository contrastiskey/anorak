// liv-factory runs the factory engine.
package main

import (
	"flag"
	"fmt"
)

// _version is overwritten at build time: go build -ldflags "-X main._version=0.18.0"
var _version = "dev"

func main() {
	showVersion := flag.Bool("version", false, "print the version and exit")
	flag.Parse()

	if *showVersion {
		fmt.Println(_version)
	}
}
