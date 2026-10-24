package main

import (
 "bytes"
 "context"
 "encoding/json"
 "fmt"
 "io"
 "time"
 "github.com/itchyny/gojq"
)

// Evaluate returns a JSON envelope containing all query results, or an error.
// Each invocation has a two-second deadline and a 10,000-result limit.
func Evaluate(query string, input string) string {
 fail := func(err error) string { b, _ := json.Marshal(map[string]interface{}{"error":err.Error()}); return string(b) }
 decoder := json.NewDecoder(bytes.NewBufferString(input))
 decoder.UseNumber()
 var value interface{}
 if err := decoder.Decode(&value); err != nil { return fail(fmt.Errorf("JSON input: %w",err)) }
 var trailing interface{}
 if err := decoder.Decode(&trailing); err != io.EOF {
  if err == nil { return fail(fmt.Errorf("JSON input: expected one document")) }
  return fail(fmt.Errorf("JSON input: %w",err))
 }
 parsed, err := gojq.Parse(query)
 if err != nil { return fail(err) }
 code, err := gojq.Compile(parsed)
 if err != nil { return fail(err) }
 ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
 defer cancel()
 iter := code.RunWithContext(ctx, value)
 values := make([]interface{},0)
 for {
  result, ok := iter.Next()
  if !ok { break }
  if err, ok := result.(error); ok { return fail(err) }
  if len(values) == 10000 { return fail(fmt.Errorf("query exceeded 10000 results")) }
  values = append(values,result)
 }
 b, err := json.Marshal(map[string]interface{}{"values":values})
 if err != nil { return fail(err) }
 return string(b)
}
func main() {}
