// Command bedrock_player is a player for testing place2mc Earth on Bedrock Dedicated Server. It joins the server
// over NetherNet, the network protocol Bedrock uses since 1.26 (as the game on a phone, console or PC does when
// it is given the server's address), with gophertunnel, then types what it is given and says what the server sent
// back. It joins without an Xbox sign-in, so the server must have online-mode=false.
//
//	bedrock_player HOST PORT NAME
//
// It takes lines on stdin: "command /place2mc:go Monaco" (typed as a player types a command), or "quit". It writes
// one JSON line per event, after "player ": start and spawn (where it came in), output (a command's answer), text
// (a message to the player), moved (the server moved it) and gone (it was disconnected, and why).
package main

import (
	"bufio"
	"context"
	"encoding/json"
	"fmt"
	"net"
	"os"
	"strings"
	"sync"
	"time"

	"github.com/df-mc/go-nethernet/endpoint"
	"github.com/google/uuid"
	"github.com/sandertv/gophertunnel/minecraft"
	"github.com/sandertv/gophertunnel/minecraft/protocol"
	"github.com/sandertv/gophertunnel/minecraft/protocol/login"
	"github.com/sandertv/gophertunnel/minecraft/protocol/packet"
)

var said sync.Mutex

// tell writes one event as a line of JSON.
func tell(event map[string]any) {
	b, _ := json.Marshal(event)
	said.Lock()
	defer said.Unlock()
	fmt.Printf("player %s\n", b)
}

func main() {
	if len(os.Args) != 4 {
		fmt.Fprintln(os.Stderr, "usage: bedrock_player HOST PORT NAME")
		os.Exit(2)
	}
	host, port, name := os.Args[1], os.Args[2], os.Args[3]
	// NetherNet's handshake is HTTP, on the server's port
	address := "http://" + net.JoinHostPort(host, port)

	ctx, cancel := context.WithTimeout(context.Background(), 60*time.Second)
	defer cancel()
	dialer := minecraft.Dialer{IdentityData: login.IdentityData{DisplayName: name}}
	conn, err := dialer.DialContextNetwork(ctx, minecraft.NetherNet{Signaling: endpoint.NewClient()}, address)
	if err != nil {
		tell(map[string]any{"e": "gone", "reason": "could not join: " + err.Error()})
		return
	}
	defer conn.Close()
	game := conn.GameData()
	tell(map[string]any{"e": "start", "x": game.PlayerPosition[0], "y": game.PlayerPosition[1],
		"z": game.PlayerPosition[2], "world": game.WorldName})
	if err := conn.DoSpawnContext(ctx); err != nil {
		tell(map[string]any{"e": "gone", "reason": "could not spawn: " + err.Error()})
		return
	}
	tell(map[string]any{"e": "spawn"})

	go func() {
		lines := bufio.NewScanner(os.Stdin)
		for lines.Scan() {
			line := strings.TrimSpace(lines.Text())
			if line == "quit" {
				_ = conn.Close()
				return
			}
			if command, ok := strings.CutPrefix(line, "command "); ok {
				err := conn.WritePacket(&packet.CommandRequest{
					CommandLine:   command,
					CommandOrigin: protocol.CommandOrigin{Origin: protocol.CommandOriginPlayer, UUID: uuid.New()},
					Version:       "latest",
				})
				if err == nil {
					err = conn.Flush()
				}
				if err != nil {
					tell(map[string]any{"e": "gone", "reason": "could not type: " + err.Error()})
				}
			}
		}
		_ = conn.Close()
	}()

	for {
		pk, err := conn.ReadPacket()
		if err != nil {
			tell(map[string]any{"e": "gone", "reason": err.Error()})
			return
		}
		switch p := pk.(type) {
		case *packet.Text:
			tell(map[string]any{"e": "text", "type": p.TextType, "message": p.Message, "parameters": p.Parameters})
		case *packet.CommandOutput:
			messages := []map[string]any{}
			for _, m := range p.OutputMessages {
				messages = append(messages, map[string]any{"id": m.Message, "ok": m.Success, "parameters": m.Parameters})
			}
			tell(map[string]any{"e": "output", "success": p.SuccessCount, "messages": messages})
		case *packet.MovePlayer:
			if p.EntityRuntimeID == game.EntityRuntimeID {
				tell(map[string]any{"e": "moved", "x": p.Position[0], "y": p.Position[1], "z": p.Position[2],
					"mode": p.Mode})
			}
		}
	}
}
