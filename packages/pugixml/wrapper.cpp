#define PUGIXML_NO_EXCEPTIONS
#define PUGIXML_NO_STL
#include "pugixml.cpp"
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

struct string_writer : pugi::xml_writer {
  char *data; size_t size;
  string_writer() : data(0), size(0) {}
  ~string_writer() { free(data); }
  void write(const void *buffer, size_t length) override {
    char *next=(char *)realloc(data,size+length+1); if (!next) abort();
    data=next; memcpy(data+size,buffer,length); size+=length; data[size]=0;
  }
};
static uint32_t result[2];
static char *answer;
static uint32_t finish(string_writer &writer) {
  free(answer); answer=writer.data; writer.data=0;
  result[0]=(uint32_t)(uintptr_t)answer; result[1]=(uint32_t)writer.size;
  return (uint32_t)(uintptr_t)result;
}
extern "C" __attribute__((export_name("cabi_realloc")))
void *cabi_realloc(void *old, size_t old_size, size_t align, size_t size) {
  (void)old_size; (void)align;
  if (!size) { free(old); return 0; }
  void *p=realloc(old,size); if (!p) abort(); return p;
}
extern "C" __attribute__((export_name("select")))
uint32_t select_nodes(char *xml, size_t xml_length, char *xpath, size_t xpath_length) {
  pugi::xml_document doc; string_writer writer;
  pugi::xml_parse_result parsed=doc.load_buffer(xml,xml_length);
  if (!parsed) {
    const char *error=parsed.description(); writer.write(error,strlen(error));
  } else {
    char *expression=(char *)malloc(xpath_length+1); if (!expression) abort();
    memcpy(expression,xpath,xpath_length); expression[xpath_length]=0;
    pugi::xpath_query query(expression); free(expression);
    if (!query) {
      const char *error=query.result().description(); writer.write(error,strlen(error));
    } else if (query.return_type()!=pugi::xpath_type_node_set) {
      const char *error="XPath must return a node set"; writer.write(error,strlen(error));
    } else {
      pugi::xpath_node_set nodes=query.evaluate_node_set(doc); nodes.sort();
      for (size_t i=0;i<nodes.size();++i) {
        if (nodes[i].attribute()) {
          const char *value=nodes[i].attribute().value(); writer.write(value,strlen(value));
        } else nodes[i].node().print(writer,"",pugi::format_raw,pugi::encoding_utf8);
        if (i+1<nodes.size()) writer.write("\n",1);
      }
    }
  }
  free(xml); free(xpath); return finish(writer);
}
extern "C" __attribute__((export_name("cabi_post_select")))
void post_select(uint32_t p) { (void)p; free(answer); answer=0; }
extern "C" __attribute__((export_name("smoke")))
int smoke(void) {
  pugi::xml_document doc;
  if (!doc.load_string("<items><item n='20'/><item n='22'/></items>")) return -1;
  pugi::xpath_query query("sum(/items/item/@n)");
  if (!query || query.evaluate_number(doc)!=42) return -2;
  string_writer writer; doc.save(writer,"",pugi::format_raw|pugi::format_no_declaration);
  return writer.size && strstr(writer.data,"n=\"22\"") ? 42 : -3;
}
